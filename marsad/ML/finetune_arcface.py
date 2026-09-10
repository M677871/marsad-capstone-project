"""
ClassSense — Fine-Tuning a Pretrained Face Recognition Backbone with ArcFace Loss
=====================================================================================
Run this in Google Colab (Runtime > Change runtime type > GPU, T4 is fine).

ENGINEERING NOTE (read this first):
Official InsightFace/ArcFace pretrained weights are distributed in ONNX/MXNet
format, not as plug-and-play PyTorch state_dicts for a custom architecture.
For a real, working fine-tuning pipeline, this script uses InceptionResnetV1
pretrained on VGGFace2 (via the `facenet-pytorch` package) as the backbone —
a legitimate pretrained face-embedding model with proper PyTorch weights.
We then fine-tune it using an ArcFace loss head, which is the actual technique
that matters (the backbone is a swappable component, same as our training script).

DATASET (for fine-tuning — a much smaller subset than full training):
https://www.kaggle.com/datasets/yakhyokhuja/webface-112x112
Use ~200-300 identities (not the full 494K images) — fine-tuning adapts an
already-capable model, it doesn't need to learn faces from zero.

WORKFLOW:
1. Mount Drive (checkpoint persistence across sessions)
2. Download dataset subset from Kaggle
3. Load pretrained InceptionResnetV1 (VGGFace2 weights)
4. Freeze early layers, add trainable ArcFace head
5. Fine-tune on the subset, checkpointing every epoch
6. Export the fine-tuned model for your production ai-worker service
"""

# ============================================================
# STEP 0 — SETUP (run once per session)
# ============================================================
# !pip install torch torchvision facenet-pytorch kaggle -q

import os
import shutil
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from torchvision import datasets, transforms
from facenet_pytorch import InceptionResnetV1

from google.colab import drive
drive.mount('/content/drive')

DRIVE_PROJECT_DIR = '/content/drive/MyDrive/classsense'
CHECKPOINT_DIR = f'{DRIVE_PROJECT_DIR}/finetune_checkpoints'
os.makedirs(CHECKPOINT_DIR, exist_ok=True)

# ============================================================
# STEP 1 — DOWNLOAD DATASET FROM KAGGLE
# ============================================================
# from google.colab import files
# files.upload()  # upload kaggle.json when prompted
# !mkdir -p ~/.kaggle
# !cp kaggle.json ~/.kaggle/
# !chmod 600 ~/.kaggle/kaggle.json
# !kaggle datasets download -d yakhyokhuja/webface-112x112 -p /content/data --unzip

RAW_DATA_DIR = '/content/data'

# ============================================================
# STEP 2 — BUILD A SMALL SUBSET FOR FINE-TUNING
# ============================================================
SUBSET_DIR = '/content/finetune_subset'
NUM_IDENTITIES = 250          # much smaller than full training — fine-tuning only
MIN_IMAGES_PER_IDENTITY = 20


def build_subset(raw_dir, subset_dir, num_identities, min_images):
    os.makedirs(subset_dir, exist_ok=True)
    identity_folders = [d for d in os.listdir(raw_dir) if os.path.isdir(os.path.join(raw_dir, d))]

    valid = []
    for ident in identity_folders:
        ident_path = os.path.join(raw_dir, ident)
        n_images = len(os.listdir(ident_path))
        if n_images >= min_images:
            valid.append((ident, n_images))

    valid.sort(key=lambda x: x[1], reverse=True)
    selected = valid[:num_identities]
    print(f"Selected {len(selected)} identities for fine-tuning (out of {len(identity_folders)} available).")

    for ident, _ in selected:
        src = os.path.join(raw_dir, ident)
        dst = os.path.join(subset_dir, ident)
        if not os.path.exists(dst):
            shutil.copytree(src, dst)

    return len(selected)


# Uncomment to build the subset (skip if already built on Drive from a prior run):
# build_subset(RAW_DATA_DIR, SUBSET_DIR, NUM_IDENTITIES, MIN_IMAGES_PER_IDENTITY)

# ============================================================
# STEP 3 — DATA LOADING
# ============================================================
IMG_SIZE = 160  # InceptionResnetV1 (VGGFace2 weights) expects 160x160
BATCH_SIZE = 64

train_transform = transforms.Compose([
    transforms.Resize((IMG_SIZE, IMG_SIZE)),
    transforms.RandomHorizontalFlip(p=0.5),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5]),
])

train_dataset = datasets.ImageFolder(SUBSET_DIR, transform=train_transform)
train_loader = DataLoader(
    train_dataset, batch_size=BATCH_SIZE, shuffle=True,
    num_workers=2, pin_memory=True, drop_last=True
)
NUM_CLASSES = len(train_dataset.classes)
print(f"Fine-tuning on {len(train_dataset)} images across {NUM_CLASSES} identities.")

# ============================================================
# STEP 4 — LOAD PRETRAINED BACKBONE (VGGFace2 weights)
# ============================================================

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"Using device: {device}")

backbone = InceptionResnetV1(pretrained='vggface2', classify=False).to(device)
# classify=False -> outputs a 512-d embedding directly, exactly what we want

# ------------------------------------------------------------
# Freeze most of the network — it already knows general face
# features from VGGFace2's ~3.3M images. We only fine-tune the
# last block(s) so it adapts without "forgetting" what it learned.
# ------------------------------------------------------------
for name, param in backbone.named_parameters():
    param.requires_grad = False

# Unfreeze the last Inception block + final linear layer
for name, param in backbone.named_parameters():
    if 'block8' in name or 'last_linear' in name or 'last_bn' in name:
        param.requires_grad = True

trainable_params = [p for p in backbone.parameters() if p.requires_grad]
print(f"Trainable parameters: {sum(p.numel() for p in trainable_params):,} "
      f"out of {sum(p.numel() for p in backbone.parameters()):,} total")

# ============================================================
# STEP 5 — ARCFACE LOSS HEAD (added on top of the pretrained backbone)
# ============================================================

class ArcMarginProduct(nn.Module):
    """
    ArcFace loss head: adds an angular margin to the target class logit
    before softmax. This is what actually makes it "ArcFace" fine-tuning
    rather than plain classification fine-tuning.
    """

    def __init__(self, in_features, out_features, s=30.0, m=0.50):
        super().__init__()
        self.s = s
        self.m = m
        self.weight = nn.Parameter(torch.FloatTensor(out_features, in_features))
        nn.init.xavier_uniform_(self.weight)

    def forward(self, embeddings, labels):
        cosine = F.linear(F.normalize(embeddings), F.normalize(self.weight))
        sine = torch.sqrt((1.0 - torch.clamp(cosine ** 2, 0, 1)))
        phi = cosine * torch.cos(torch.tensor(self.m)) - sine * torch.sin(torch.tensor(self.m))

        one_hot = torch.zeros_like(cosine)
        one_hot.scatter_(1, labels.view(-1, 1), 1)

        logits = one_hot * phi + (1.0 - one_hot) * cosine
        logits *= self.s
        return logits


arc_head = ArcMarginProduct(in_features=512, out_features=NUM_CLASSES).to(device)

# ============================================================
# STEP 6 — TRAINING LOOP WITH CHECKPOINT/RESUME
# ============================================================

LEARNING_RATE = 1e-4   # small — this is fine-tuning, not training from scratch
NUM_EPOCHS = 10        # fine-tuning needs far fewer epochs than full training

optimizer = torch.optim.Adam(
    trainable_params + list(arc_head.parameters()),
    lr=LEARNING_RATE
)
criterion = nn.CrossEntropyLoss()

# ---- Resume from last checkpoint if one exists ----
start_epoch = 0
existing_ckpts = sorted(Path(CHECKPOINT_DIR).glob('epoch_*.pth'))
if existing_ckpts:
    latest_ckpt = existing_ckpts[-1]
    checkpoint = torch.load(latest_ckpt, map_location=device)
    backbone.load_state_dict(checkpoint['backbone_state_dict'])
    arc_head.load_state_dict(checkpoint['arc_head_state_dict'])
    optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
    start_epoch = checkpoint['epoch'] + 1
    print(f"Resumed from {latest_ckpt}, starting at epoch {start_epoch}")

for epoch in range(start_epoch, NUM_EPOCHS):
    backbone.train()
    arc_head.train()
    running_loss = 0.0
    correct = 0
    total = 0

    for batch_idx, (images, labels) in enumerate(train_loader):
        images, labels = images.to(device), labels.to(device)

        optimizer.zero_grad()
        embeddings = F.normalize(backbone(images), p=2, dim=1)
        logits = arc_head(embeddings, labels)
        loss = criterion(logits, labels)
        loss.backward()
        optimizer.step()

        running_loss += loss.item()
        preds = logits.argmax(dim=1)
        correct += (preds == labels).sum().item()
        total += labels.size(0)

        if batch_idx % 20 == 0:
            print(f"Epoch {epoch} | Batch {batch_idx}/{len(train_loader)} "
                  f"| Loss {loss.item():.4f} | Running Acc {correct/total:.4f}")

    epoch_acc = correct / total
    print(f"=== Epoch {epoch} complete | Avg Loss {running_loss/len(train_loader):.4f} "
          f"| Train Acc {epoch_acc:.4f} ===")

    ckpt_path = f'{CHECKPOINT_DIR}/epoch_{epoch:03d}.pth'
    torch.save({
        'epoch': epoch,
        'backbone_state_dict': backbone.state_dict(),
        'arc_head_state_dict': arc_head.state_dict(),
        'optimizer_state_dict': optimizer.state_dict(),
        'train_acc': epoch_acc,
    }, ckpt_path)
    print(f"Checkpoint saved: {ckpt_path}")

# ============================================================
# STEP 7 — EXPORT FINE-TUNED MODEL FOR PRODUCTION USE
# ============================================================
final_path = f'{DRIVE_PROJECT_DIR}/finetuned_facenet_arcface_final.pth'
torch.save(backbone.state_dict(), final_path)
print(f"Fine-tuned model saved to: {final_path}")
print("Download this file and place it in ai-worker/recognition/weights/")
print("\nNOTE: this backbone outputs 512-d embeddings from 160x160 input images —")
print("make sure your production embedder.py preprocessing matches (resize to 160,")
print("same normalization), and update evaluate_lfw.py's IMG_SIZE to 160 as well")
print("if you evaluate this specific model.")
