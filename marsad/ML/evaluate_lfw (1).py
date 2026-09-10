"""
ClassSense — LFW Verification Evaluation Script
==================================================
Evaluates your trained/fine-tuned face embedding model using the
standard LFW (Labeled Faces in the Wild) verification benchmark.

This is DIFFERENT from training accuracy. Training accuracy tells you
how well the model classifies identities it was trained on. LFW
verification tells you how well it generalizes to pairs of faces
it has NEVER seen — which is what actually matters for attendance
(recognizing enrolled students the model wasn't trained on).

METHOD:
LFW provides ~6,000 pairs of face images, half labeled "same person"
and half "different person." We:
  1. Compute the embedding for both images in each pair
  2. Compute cosine similarity between the two embeddings
  3. Pick a threshold: similarity above it = "same person"
  4. Measure accuracy against the true labels
  5. Report accuracy, plus the false-acceptance / false-rejection
     tradeoff at different thresholds — exactly the numbers your
     final report needs.

DATASET:
Search Kaggle for "LFW pairs" or "Labeled Faces in the Wild" —
several mirrors provide both the aligned images and the official
pairs.txt file listing which pairs to test and their labels.
Official reference: http://vis-www.cs.umass.edu/lfw/
"""

import os
from pathlib import Path

import torch
import torch.nn.functional as F
import numpy as np
from PIL import Image
from torchvision import transforms
from sklearn.model_selection import KFold

# ============================================================
# CONFIG — adjust these paths to match your setup
# ============================================================
LFW_IMAGE_DIR = '/content/lfw'              # folder of aligned LFW face images
LFW_PAIRS_FILE = '/content/lfw/pairs.txt'    # official pairs file
MODEL_WEIGHTS_PATH = '/content/drive/MyDrive/classsense/fine_tuned_arcface_final.pth'
IMG_SIZE = 112
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# ============================================================
# LOAD YOUR TRAINED MODEL
# ============================================================
# Reuses the same MobileFaceNet class from train_arcface.py.
# Copy that class definition here, or import it if running as a module.

from train_arcface import MobileFaceNet  # assumes train_arcface.py is in the same folder

model = MobileFaceNet(embedding_size=512).to(device)
model.load_state_dict(torch.load(MODEL_WEIGHTS_PATH, map_location=device))
model.eval()
print(f"Loaded model from {MODEL_WEIGHTS_PATH}")

# ============================================================
# IMAGE PREPROCESSING (must match training preprocessing exactly)
# ============================================================
transform = transforms.Compose([
    transforms.Resize((IMG_SIZE, IMG_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5]),
])


def load_image(path):
    img = Image.open(path).convert('RGB')
    return transform(img).unsqueeze(0).to(device)


def get_embedding(path):
    with torch.no_grad():
        img = load_image(path)
        embedding = model(img)
    return embedding.cpu().numpy().flatten()


# ============================================================
# PARSE THE LFW PAIRS FILE
# ============================================================
# Official format: first line = number of folds and pairs per fold,
# then either:
#   name  n1  n2       -> same person, two different images
#   name1 n1  name2 n2 -> different people

def parse_pairs_file(pairs_path, image_dir):
    pairs = []
    labels = []

    with open(pairs_path, 'r') as f:
        lines = f.readlines()

    # skip header line
    for line in lines[1:]:
        parts = line.strip().split('\t')
        if len(parts) == 3:
            name, idx1, idx2 = parts
            img1 = os.path.join(image_dir, name, f"{name}_{int(idx1):04d}.jpg")
            img2 = os.path.join(image_dir, name, f"{name}_{int(idx2):04d}.jpg")
            label = 1  # same person
        elif len(parts) == 4:
            name1, idx1, name2, idx2 = parts
            img1 = os.path.join(image_dir, name1, f"{name1}_{int(idx1):04d}.jpg")
            img2 = os.path.join(image_dir, name2, f"{name2}_{int(idx2):04d}.jpg")
            label = 0  # different people
        else:
            continue

        if os.path.exists(img1) and os.path.exists(img2):
            pairs.append((img1, img2))
            labels.append(label)

    return pairs, labels


# ============================================================
# COMPUTE SIMILARITIES FOR ALL PAIRS
# ============================================================

def compute_similarities(pairs):
    similarities = []
    for img1_path, img2_path in pairs:
        emb1 = get_embedding(img1_path)
        emb2 = get_embedding(img2_path)
        # cosine similarity between two L2-normalized embeddings
        sim = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
        similarities.append(sim)
    return np.array(similarities)


# ============================================================
# FIND BEST THRESHOLD AND REPORT ACCURACY (10-fold, LFW standard)
# ============================================================

def evaluate(similarities, labels, num_folds=10):
    labels = np.array(labels)
    kfold = KFold(n_splits=num_folds, shuffle=False)
    accuracies = []
    thresholds_tested = np.arange(-1.0, 1.0, 0.01)

    for train_idx, test_idx in kfold.split(similarities):
        train_sims, train_labels = similarities[train_idx], labels[train_idx]
        test_sims, test_labels = similarities[test_idx], labels[test_idx]

        # find best threshold on the training fold
        best_thresh, best_acc = 0, 0
        for thresh in thresholds_tested:
            preds = (train_sims > thresh).astype(int)
            acc = (preds == train_labels).mean()
            if acc > best_acc:
                best_acc, best_thresh = acc, thresh

        # apply that threshold to the held-out test fold
        test_preds = (test_sims > best_thresh).astype(int)
        test_acc = (test_preds == test_labels).mean()
        accuracies.append(test_acc)

    return np.mean(accuracies), np.std(accuracies)


def false_accept_reject_at_thresholds(similarities, labels, thresholds=(0.3, 0.4, 0.5, 0.6, 0.7)):
    """
    Reports False Acceptance Rate (FAR) and False Rejection Rate (FRR)
    at several fixed thresholds — the exact numbers to put in your
    report's evaluation table.
    """
    labels = np.array(labels)
    results = []
    for thresh in thresholds:
        preds = (similarities > thresh).astype(int)

        false_accepts = ((preds == 1) & (labels == 0)).sum()
        false_rejects = ((preds == 0) & (labels == 1)).sum()
        total_different = (labels == 0).sum()
        total_same = (labels == 1).sum()

        far = false_accepts / total_different if total_different else 0
        frr = false_rejects / total_same if total_same else 0

        results.append({
            'threshold': thresh,
            'FAR': far,
            'FRR': frr,
            'accuracy': (preds == labels).mean(),
        })
    return results


# ============================================================
# RUN EVALUATION
# ============================================================
if __name__ == '__main__':
    print("Parsing LFW pairs...")
    pairs, labels = parse_pairs_file(LFW_PAIRS_FILE, LFW_IMAGE_DIR)
    print(f"Loaded {len(pairs)} pairs ({sum(labels)} same-person, {len(labels)-sum(labels)} different-person)")

    print("Computing embeddings and similarities (this takes a while)...")
    similarities = compute_similarities(pairs)

    print("\n=== 10-Fold Cross-Validation Accuracy ===")
    mean_acc, std_acc = evaluate(similarities, labels)
    print(f"LFW Verification Accuracy: {mean_acc*100:.2f}% (+/- {std_acc*100:.2f}%)")

    print("\n=== False Accept / False Reject Rates at Fixed Thresholds ===")
    far_frr_results = false_accept_reject_at_thresholds(similarities, labels)
    for r in far_frr_results:
        print(f"Threshold {r['threshold']:.2f} | Accuracy {r['accuracy']*100:.2f}% "
              f"| FAR {r['FAR']*100:.2f}% | FRR {r['FRR']*100:.2f}%")

    print("\nFor your report: run this BEFORE fine-tuning (using the pretrained")
    print("baseline model) and AFTER fine-tuning (using your final model),")
    print("then compare the two accuracy numbers side by side. That comparison")
    print("IS your evaluation chapter.")
