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

{{- define "bloodhound.llmEnv" -}}
- name: LLM_PROVIDER
  value: {{ .Values.llm.provider | quote }}
- name: LLM_URL
  value: {{ default "http://ollama:11434" .Values.llm.baseUrl | quote }}
- name: LLM_MODEL
  value: {{ .Values.llm.model | quote }}
{{- with .Values.langfuse.baseUrl }}
- name: LANGFUSE_BASE_URL
  value: {{ . | quote }}
{{- end }}
{{- end }}

{{- define "bloodhound.secretEnv" -}}
# Secret values (LLM_API_KEY, LANGFUSE_*_KEY), see README
envFrom:
  - secretRef:
      name: {{ .Values.secrets.existingSecret | quote }}
      optional: true
{{- end }}
