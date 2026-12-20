{{- define "bloodhound.name" -}}
bh-{{ .Release.Name }}
{{- end }}

{{- define "bloodhound.selector" -}}
app.kubernetes.io/name: bloodhound
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end }}

{{- define "bloodhound.sharedContainer" -}}
image: {{ .Values.image | quote }}
imagePullPolicy: {{ .Values.imagePullPolicy }}
volumeMounts:
{{- range list "input" "data" "output" }}
  - name: files
    mountPath: /app/{{ . }}
    subPath: {{ . }}
{{- end }}
{{- end }}

{{- define "bloodhound.ollamaEnv" -}}
- name: LLM_PROVIDER
  value: {{ .Values.ollama.provider | default "ollama" | quote }}
- name: LLM_URL
  value: {{ .Values.ollama.host | quote }}
- name: LLM_MODEL
  value: {{ .Values.ollama.model | quote }}
{{- if .Values.ollama.apiKeySecret }}
- name: LLM_API_KEY
  valueFrom:
    secretKeyRef:
      name: {{ .Values.ollama.apiKeySecret | quote }}
      key: api-key
{{- else if .Values.ollama.apiKey }}
- name: LLM_API_KEY
  value: {{ .Values.ollama.apiKey | quote }}
{{- end }}
{{- end }}
