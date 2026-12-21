# Deploy Bloodhound with Helm

Prerequisites: a cluster with a default StorageClass (or a writable PVC), amd64 nodes (the
default image `docker.io/schiggyldk/bloodhound-f14:0.2.0` from Docker Hub is built for
linux/amd64 only), and a reachable local LLM server (Ollama or OpenAI-compatible) with the
selected model already
pulled. The chart installs only Bloodhound, not an LLM server or an observability stack.

For an image **without the tracing SDK**, build from the application revision before tracing
was added. From the repository root, replace the example image reference with your registry:

```sh
IMAGE=registry.example.org/team/bloodhound:pre-tracing-b359777
git archive b3597777467bc2e831c831a7617fea9d46256377 | docker build -t "$IMAGE" -
docker push "$IMAGE"

helm upgrade --install meetings ./charts/bloodhound \
  --set-string image="$IMAGE" \
  --set-string ollama.host=http://ollama:11434 \
  --set-string ollama.model=llama3.1 --wait
kubectl port-forward svc/bh-meetings 8501:8501 8000:8000
```

Open http://localhost:8501 (UI) or http://localhost:8000/docs (API). The default
Ollama address assumes a Service named `ollama` in the same namespace. For another local
LLM server with an OpenAI-compatible API (vLLM, llama.cpp, LocalAI), set
`ollama.provider=openai` and `ollama.host=http://<service>:<port>/v1`. If exposing
the API via your own gateway, set `publicApiUrl` to the URL the browser can reach.
The chart does not configure public access or authentication.

API and UI share a single pod and a volume for `input/`, `data/` and `output/`.
Prompts and definitions come from the image. Keep the single replica and Recreate
strategy: the app stores its state in local files. Demo seeding is disabled.

**Storage lifecycle:** uninstalling deletes a chart-created PVC and may delete its
backing volume. For data that must outlive the release, back it up and install with
`--set-string persistence.existingClaim=my-claim`. Other settings are in [values.yaml](values.yaml).
