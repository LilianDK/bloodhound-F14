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
- name: OLLAMA_HOST
  value: {{ .Values.ollama.host | quote }}
- name: OLLAMA_MODEL
  value: {{ .Values.ollama.model | quote }}
{{- end }}
