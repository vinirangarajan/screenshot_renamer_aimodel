# Smart Screenshot Renamer

A small, on-device AI project that looks at an image (a screenshot, a ticket, a bill) and works out what kind of file it is, so it can later be renamed to something meaningful instead of `Screenshot_2026-11-19_204312.png`.

> **Status:** work in progress. The classifier is finished. Field extraction, name building and the desktop app are still to come.

## What it does today

The notebook builds and tests a lightweight classifier that sorts images into four categories:

| Category | Examples |
|---|---|
| `ticket` | train, flight, bus tickets |
| `utility` | WiFi, gas, electricity, mobile bills |
| `chatapp` | WhatsApp, Telegram, Facebook, Instagram, Snapchat screenshots |
| `movie` | movie ticket bookings |

It also decides when **not** to guess. If the model is not confident enough, or the OCR text is too short, the file is marked `needs review` instead of being auto-renamed.

## How it works

```
image -> OCR (text from the image) -> clean text -> classifier -> label + confidence -> auto-rename or needs review
```

1. **OCR:** [RapidOCR](https://github.com/RapidAI/RapidOCR) (ONNX) reads the text from the image. Images smaller than 1000 px are upscaled 2x first, which clearly improved OCR on small screenshots.
2. **Text cleaning:** lowercase, remove numbers and symbols (numbers such as years leaked the answer during training), and keep movie-format words like `2D` and `3D`.
3. **Classifier:** TF-IDF on character n-grams (2-5) plus logistic regression. Character n-grams cope with OCR output where words are glued together or misspelled.
4. **Confidence threshold:** predictions below the threshold go to `needs review`. This favours skipping a file over renaming it wrongly.

## Results so far

Evaluated with 5-fold cross-validation on 129 images (about 30-35 per category):

- Keyword baseline (no ML): about 85% accuracy
- Final classifier: about 98% accuracy, with 0 wrong predictions above the confidence threshold

These numbers come from a small dataset that contains some similar-looking images, so they are probably optimistic. A separate set of new images was used to check predictions by eye, and more varied training data would raise confidence further.

## Tech stack

- Python, Google Colab (run from VS Code)
- RapidOCR, OpenCV
- scikit-learn, pandas, NumPy, joblib

## Running the notebook

1. Open `screenshot_renamer.ipynb` in VS Code or Colab.
2. Install the packages in the first cell:
   ```
   pip install rapidocr-onnxruntime scikit-learn pandas
   ```
3. Put your own images in category folders (`samples/ticket/`, `samples/utility/`, `samples/chatapp/`, `samples/movie/`). The folder name is used as the label.
4. Run the cells in order: convert images, run OCR, clean text, train, save the model.

WebP images are converted to PNG with OpenCV, because Pillow failed to decode them in the Colab environment.

## Data and privacy

The training images and the saved model are **not included** in this repository, because the samples can contain personal documents. `samples/`, `test_holdout/`, `*.joblib` and `*.csv` are excluded through `.gitignore`. Use your own images to reproduce the results.

## Roadmap

- [x] Image collection and labelling (4 categories)
- [x] OCR with upscaling for small images
- [x] Text-based classifier with confidence threshold
- [ ] Field extraction: date, amount, merchant, movie name, route
- [ ] Name builder with templates (for example `ticket_irctc_2026-08-26.png`)
- [ ] Dry-run mode that prints `old name -> proposed name`
- [ ] Move notebook code into reusable `src/` modules
- [ ] Desktop app that watches a folder, with an undo log for every rename
- [ ] More categories and PDF support

## Safety principles

- Never rename on a low-confidence guess.
- Always keep a log so every rename can be undone.
- Keep all processing on the user's own device.
