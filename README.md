# Image Code Extractor

A small FastAPI app that uploads a code screenshot, runs PaddleOCR, and shows the original image beside the extracted code.

## Run Locally

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Run With Docker

Build the image:

```bash
docker build -t image-code-extractor .
```

Run the container:

```bash
docker run --rm -p 8000:8000 image-code-extractor
```

Open `http://127.0.0.1:8000`.

The first OCR request may take longer because PaddleOCR can initialize and download model files on first use.

Uploaded images are not stored. The server uses a temporary file for OCR and deletes it after each request.

## API

- `GET /` renders the upload page.
- `POST /upload` accepts an image file field named `file`.
- `GET /health` returns a simple health response.
