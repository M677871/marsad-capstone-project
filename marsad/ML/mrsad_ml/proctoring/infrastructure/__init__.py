"""The only part of proctoring that imports Ultralytics or PIL at run time.

| Layer | Holds |
|---|---|
| `loading/` | the stock YOLO weights (`load_yolo`) |
| `inference/` | the YOLO adapter (`YoloObjectDetector`) |
"""
