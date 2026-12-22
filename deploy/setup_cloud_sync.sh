#!/usr/bin/env bash
set -euo pipefail

# Idempotent Google Cloud setup for Uruguay Claro auto-updating architecture.
# Region defaults to southamerica-east1 (low latency to Uruguay + unblocks direct ARCE RSS).
#
# Usage:
#   PROJECT_ID=my-gcp-project BUCKET_NAME=my-uruguay-claro-data ./deploy/setup_cloud_sync.sh

PROJECT_ID="${PROJECT_ID:?Definí PROJECT_ID=tu-proyecto-gcp}"
REGION="${REGION:-southamerica-east1}"
BUCKET_NAME="${BUCKET_NAME:-${PROJECT_ID}-uruguay-claro-data}"
SERVICE_NAME="${SERVICE_NAME:-uruguay-claro}"
JOB_NAME="${JOB_NAME:-uruguay-claro-sync}"
SCHEDULER_NAME="${SCHEDULER_NAME:-uruguay-claro-daily-sync}"
IMAGE_URI="${IMAGE_URI:-gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest}"
SYNC_PREFIX="${SYNC_PREFIX:-uruguay-claro}"
SCHEDULE="${SCHEDULE:-0 7 * * *}" # 07:00 UTC = 04:00 Uruguay

echo "==> Configuring project ${PROJECT_ID} (${REGION})..."
gcloud config set project "${PROJECT_ID}"

gcloud services enable \
  run.googleapis.com \
  cloudscheduler.googleapis.com \
  cloudbuild.googleapis.com \
  storage.googleapis.com

if ! gcloud storage buckets describe "gs://${BUCKET_NAME}" >/dev/null 2>&1; then
  echo "==> Creating GCS bucket gs://${BUCKET_NAME}..."
  gcloud storage buckets create "gs://${BUCKET_NAME}" --location="${REGION}" --uniform-bucket-level-access
else
  echo "==> Bucket gs://${BUCKET_NAME} already exists."
fi

echo "==> Building container image ${IMAGE_URI}..."
gcloud builds submit --tag "${IMAGE_URI}" .

echo "==> Deploying Cloud Run Service (${SERVICE_NAME})..."
gcloud run deploy "${SERVICE_NAME}" \
  --image="${IMAGE_URI}" \
  --region="${REGION}" \
  --allow-unauthenticated \
  --memory=1Gi \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=3 \
  --set-env-vars="READONLY_DB=1,SYNC_GCS_BUCKET=${BUCKET_NAME},SYNC_GCS_PREFIX=${SYNC_PREFIX},AUTO_SYNC_ENABLED=0,AUTO_SYNC_CHECK_MINUTES=60"

echo "==> Deploying Cloud Run Job (${JOB_NAME})..."
if gcloud run jobs describe "${JOB_NAME}" --region="${REGION}" >/dev/null 2>&1; then
  gcloud run jobs update "${JOB_NAME}" \
    --image="${IMAGE_URI}" \
    --region="${REGION}" \
    --memory=1Gi \
    --cpu=1 \
    --task-timeout=1800s \
    --set-env-vars="READONLY_DB=0" \
    --command="uv" \
    --args="--directory,backend,run,--no-sync,uruguay-claro-update,--auto,--gcs-bucket,${BUCKET_NAME},--gcs-prefix,${SYNC_PREFIX}"
else
  gcloud run jobs create "${JOB_NAME}" \
    --image="${IMAGE_URI}" \
    --region="${REGION}" \
    --memory=1Gi \
    --cpu=1 \
    --task-timeout=1800s \
    --set-env-vars="READONLY_DB=0" \
    --command="uv" \
    --args="--directory,backend,run,--no-sync,uruguay-claro-update,--auto,--gcs-bucket,${BUCKET_NAME},--gcs-prefix,${SYNC_PREFIX}"
fi

JOB_URI="https://${REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${PROJECT_ID}/jobs/${JOB_NAME}:run"
SA_EMAIL="$(gcloud projects describe "${PROJECT_ID}" --format='value(projectNumber)')-compute@developer.gserviceaccount.com"

echo "==> Creating/updating Cloud Scheduler (${SCHEDULER_NAME}: ${SCHEDULE} UTC)..."
if gcloud scheduler jobs describe "${SCHEDULER_NAME}" --location="${REGION}" >/dev/null 2>&1; then
  gcloud scheduler jobs update http "${SCHEDULER_NAME}" \
    --location="${REGION}" \
    --schedule="${SCHEDULE}" \
    --uri="${JOB_URI}" \
    --http-method=POST \
    --oauth-service-account-email="${SA_EMAIL}"
else
  gcloud scheduler jobs create http "${SCHEDULER_NAME}" \
    --location="${REGION}" \
    --schedule="${SCHEDULE}" \
    --uri="${JOB_URI}" \
    --http-method=POST \
    --oauth-service-account-email="${SA_EMAIL}"
fi

echo "==> Done! Recordá configurar OPENROUTER_API_KEY como secreto en Cloud Run Service y Job."
