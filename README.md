# Global-SNL-Intel

Local MVP for a human-in-the-loop satirical news pipeline.

## Setup

1. Create and activate a virtual environment.
2. Install dependencies:
   `pip install -r requirements.txt`
3. Set `GOOGLE_API_KEY` in your environment.
4. Optional: set Bright Data Unlocker env vars:
   `BRIGHTDATA_API_KEY` and `BRIGHTDATA_ZONE`.

## Run

Backend test:

`python main_backend.py`

Streamlit app:

`streamlit run app.py`

## Deploy (GitHub Actions)

This repo includes a deploy workflow at `.github/workflows/deploy.yml`.
It uploads the project to your server via rsync and can optionally run a remote command.

### Required GitHub Secrets

- `DEPLOY_HOST`: server host
- `DEPLOY_USER`: ssh user
- `DEPLOY_KEY`: ssh private key (no passphrase)
- `DEPLOY_PATH`: target path on server
- `DEPLOY_PORT`: ssh port (optional, default 22)

### Optional Secret

- `DEPLOY_CMD`: remote command to run after upload

Example `DEPLOY_CMD`:

`cd /path/to/project && source venv/bin/activate && pip install -r requirements.txt`
