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
{{- if .Values.llm.caConfigMap }}
  - name: llm-ca
    mountPath: /etc/bloodhound-ca
    readOnly: true
{{- end }}
{{- end }}

{{- define "bloodhound.llmEnv" -}}
- name: LLM_PROVIDER
  value: {{ .Values.llm.provider | quote }}
- name: LLM_URL
  value: {{ default "http://ollama:11434" .Values.llm.baseUrl | quote }}
- name: LLM_MODEL
  value: {{ .Values.llm.model | quote }}
- name: LLM_VERIFY_TLS
  value: {{ .Values.llm.verifyTls | quote }}
- name: LLM_CONTEXT
  value: {{ .Values.llm.context | quote }}
{{- with .Values.llm.resultLanguage }}
- name: RESULT_LANGUAGE
  value: {{ . | quote }}
{{- end }}
{{- if .Values.llm.caConfigMap }}
- name: SSL_CERT_FILE
  value: {{ printf "/etc/bloodhound-ca/%s" .Values.llm.caKey | quote }}
{{- end }}
{{- with .Values.langfuse.baseUrl }}
- name: LANGFUSE_BASE_URL
  value: {{ . | quote }}
{{- end }}
{{- end }}

{{- define "bloodhound.secretEnv" -}}
# Secret values (LLM_API_KEY, LANGFUSE_*_KEY, DOCSI_API_KEY), see README
envFrom:
  - secretRef:
      name: {{ .Values.secrets.existingSecret | quote }}
      optional: true
{{- end }}
