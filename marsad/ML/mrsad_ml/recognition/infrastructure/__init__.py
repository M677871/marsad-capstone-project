"""The only part of recognition that imports torch, facenet-pytorch or PIL at run time.

| Layer | Holds |
|---|---|
| `loading/` | weights to a network: the checkpoint, the VGGFace2 cache, the SHA-256 |
| `inference/` | running models: MTCNN, the face embedder, flip averaging, batching crops |
| `imaging/` | image warps: five-point alignment |
"""
