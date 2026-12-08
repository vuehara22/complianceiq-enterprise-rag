# Deployment

The cloud workspace preview is private. Public GitHub publication and external deployment require approval.

## Local development

Use Python 3.11+ and Node.js 22+. Launch the backend from `backend` and the UI from `frontend`. The default runtime uses synthetic fixtures and needs no external API.

## Container build certificate

Builds normally use the base images' trusted CA bundles. On a managed network with a custom trust root, pass the approved CA bundle to BuildKit as the optional `build_ca` secret. The package installers use it only during dependency installation. The certificate bundle is excluded from image layers.

```sh
docker buildx build --secret id=build_ca,src=/path/to/approved-ca-bundle.pem \
  -t complianceiq-enterprise-rag-backend -f backend/Dockerfile --load .
docker buildx build --secret id=build_ca,src=/path/to/approved-ca-bundle.pem \
  -t complianceiq-enterprise-rag-frontend -f frontend/Dockerfile --load .
docker compose up --no-build
```

## Public hosting design

Run the backend as a long-lived Python container with persistent storage and a health probe at `/health`. Options to evaluate include a container PaaS or a managed container service with a persistent volume. Use a single worker and instance for SQLite demo persistence. Start with a memory budget that can accommodate Python, analytics, and the optional ONNX model. Measure actual memory, cold start, and latency on the deployment target. Preload a pinned model artifact during image build or volume provisioning. Configure lexical fallback when the target cannot host the artifact. Background evaluations and uploads should use a queue for higher-throughput production deployment.

Set `COMPLIANCEIQ_DATA_DIR` to the mounted data directory. Set `COMPLIANCEIQ_MODEL_DIR` if hosting the reproducible model. Set `CORS_ORIGINS` to the exact permitted origins when serving direct cross-origin requests. Add upstream body limits, independent rate limits, and a retention cleanup job. Preserve the default synthetic-only warning and sandbox identity indicator.

Configure Vercel with root directory `frontend`, the Next.js preset, and `BACKEND_URL` set to the backend HTTPS origin. Rebuild after a backend origin change so rewritten routes resolve correctly. The Python service must be reachable from Vercel. Verify health, document loading, role switching, upload, assessment, and evaluation from the deployed URL.

```mermaid
flowchart LR
  Visitor --> CDN[Vercel Next.js]
  CDN --> API[Python container]
  API --> Disk[Persistent demo data volume]
  API --> Model[Optional pinned ONNX model]
```

## After publication approval

Create an empty GitHub repository named `complianceiq-enterprise-rag`. Review ignored files and scan the working tree and history for secrets before the first push. The repository has no selected public license.

```sh
git init -b main
git add .
git diff --cached --stat
git commit -m "Add ComplianceIQ enterprise compliance intelligence prototype"
git remote add origin https://github.com/OWNER/complianceiq-enterprise-rag.git
git push -u origin main
```

After deployment approval, link the frontend directory to the intended Vercel project, configure `BACKEND_URL`, then run `vercel deploy --prod` from `frontend`. Configure the Python service before starting the frontend deployment. Confirm plan costs and storage policy with the deployment owner.
