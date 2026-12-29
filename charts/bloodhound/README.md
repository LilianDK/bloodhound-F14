# Deploy Bloodhound with Helm

Prerequisites: a cluster with a default StorageClass (or a writable PVC), amd64 nodes (the
default image `docker.io/schiggyldk/bloodhound-f14:0.2.1` from Docker Hub is built for
linux/amd64 only), and a reachable local LLM server (Ollama or OpenAI-compatible) with the
selected model available. The chart installs only Bloodhound, not an LLM server or an
observability stack.

## Argo CD

Same setup as the other apps: Argo CD syncs `charts/bloodhound` with `values-prod.yaml`,
rollback = Git revert.

| Field | Value |
|---|---|
| Repository URL | `https://github.com/LilianDK/bloodhound-F14.git` |
| Revision | `main` |
| Path | `charts/bloodhound` |
| Helm Values Files | `values-prod.yaml` |
| Helm parameter | `llm.baseUrl` = base URL of your LLM server, e.g. `https://<llm-server>/api/v1` |

The LLM address is set as a parameter in Argo CD and not in the repository, because the
repository is public. Provider and model are in [values-prod.yaml](values-prod.yaml).

**API key:** secret values never go into the values. The chart reads the Secret
`bloodhound-secrets`, which the platform repository provides in the app's namespace. It needs
the key `LLM_API_KEY` (exactly this name, because `envFrom` uses the keys as variable names),
optionally also `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`, or `DOCSI_API_KEY`. After changing it, restart
the deployment. Without the platform repository, create the Secret by hand:

```sh
kubectl -n <namespace> create secret generic bloodhound-secrets \
  --from-literal=LLM_API_KEY='<key>'
# optional Langfuse keys: --from-literal=LANGFUSE_PUBLIC_KEY=... --from-literal=LANGFUSE_SECRET_KEY=...
kubectl -n <namespace> rollout restart deployment bh-<release>
```

Both containers read it with `envFrom`. If the Secret is missing, the pod starts anyway
(the LLM then answers "unauthorized"). Another Secret name: `secrets.existingSecret`.

**LLM server with an internal CA** (error `CERTIFICATE_VERIFY_FAILED`): put the CA certificate
into a ConfigMap and set the parameter `llm.caConfigMap=llm-ca`:

```sh
kubectl -n <namespace> create configmap llm-ca --from-file=ca.crt=<internal-ca>.pem
```

Without the CA file, `llm.verifyTls=false` turns the certificate check off. The API key and the
meeting texts then go to any server that answers at this address, so use it only in your own
network.

`GET /llm` of the API shows whether the LLM server is reachable, and the exact error.

## Helm by hand

```sh
helm upgrade --install meetings ./charts/bloodhound \
  --set-string llm.provider=openai \
  --set-string llm.baseUrl=http://vllm.llm.svc:8000/v1 \
  --set-string llm.model=qwen3:8b --wait
kubectl port-forward svc/bh-meetings 8501:8501 8000:8000
```

Open http://localhost:8501 (UI) or http://localhost:8000/docs (API).

| Value | Default | Meaning |
|---|---|---|
| `image` | `docker.io/schiggyldk/bloodhound-f14:0.2.1` | app image |
| `imagePullSecrets` | `[]` | only for a private registry |
| `podSecurityContext` | `fsGroup: 65532` | makes the volume writable for the non-root user of the image |
| `llm.provider` | `ollama` | `ollama` or `openai` (OpenAI-compatible: vLLM, llama.cpp, LocalAI, ...) |
| `llm.baseUrl` | `http://ollama:11434` | server address; for `openai` including `/v1` |
| `llm.model` | `llama3.1` | model name as the server lists it |
| `llm.verifyTls` | `true` | `false` accepts any certificate of the LLM server |
| `llm.caConfigMap` | *(empty)* | ConfigMap with the internal CA (PEM) |
| `llm.caKey` | `ca.crt` | key in that ConfigMap |
| `secrets.existingSecret` | `bloodhound-secrets` | Secret with `LLM_API_KEY` and optional Langfuse and docsi keys |
| `langfuse.baseUrl` | *(empty)* | self-hosted Langfuse for tracing |
| `docsi.baseUrl` | *(empty = off)* | docsi server for "Send to docsi"; key `DOCSI_API_KEY` in the Secret |
| `publicApiUrl` | `http://localhost:8000` | API URL the browser can reach (links to originals) |

Public cloud LLM APIs are refused by the app. If exposing the API via your own gateway,
set `publicApiUrl` to the URL the browser can reach. The chart does not configure public
access or authentication.

For an image **without the tracing SDK**, build from the application revision before tracing
was added and set `image` to it:

```sh
IMAGE=registry.example.org/team/bloodhound:pre-tracing-b359777
git archive b3597777467bc2e831c831a7617fea9d46256377 | docker build -t "$IMAGE" -
docker push "$IMAGE"
```

That old revision only knows `OLLAMA_HOST`/`OLLAMA_MODEL`, so it works with Ollama only.

API and UI share a single pod and a volume for `input/`, `data/` and `output/`.
Prompts and definitions come from the image. Keep the single replica and Recreate
strategy: the app stores its state in local files. Demo seeding is disabled.

**Non-root image:** images after 0.2.1 run as user 65532 without a shell (`kubectl exec ... sh`
does not work, use `kubectl debug`). `fsGroup` gives this user access to the volume. If your
storage does not support `fsGroup` (e.g. some NFS or hostPath volumes), change the owner of the
files to 65532 yourself.

**Storage lifecycle:** uninstalling deletes a chart-created PVC and may delete its
backing volume. For data that must outlive the release, back it up and install with
`--set-string persistence.existingClaim=my-claim`. Other settings are in [values.yaml](values.yaml).
