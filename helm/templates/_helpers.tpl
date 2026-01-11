{{/* vim: set filetype=mustache: */}}
{{/*
Expand the name of the chart.
*/}}
{{- define "beavers-choice-agent-system.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Create a default fully qualified app name.
We truncate at 63 chars because some Kubernetes name fields are limited to this (by the DNS naming spec).
If release name contains chart name it will be used as a full name.
*/}}
{{- define "beavers-choice-agent-system.fullname" -}}
{{- if .Values.agent.fullnameOverride -}}
{{- .Values.agent.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := default .Chart.Name .Values.agent.nameOverride -}}
{{- if contains $name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "beavers-choice-agent-system.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Common labels
*/}}
{{- define "beavers-choice-agent-system.labels" -}}
helm.sh/chart: {{ include "beavers-choice-agent-system.chart" . }}
{{ include "beavers-choice-agent-system.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{/*
Selector labels
*/}}
{{- define "beavers-choice-agent-system.selectorLabels" -}}
app.kubernetes.io/name: {{ include "beavers-choice-agent-system.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{/*
Create the name of the service account to use
*/}}
{{- define "beavers-choice-agent-system.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
    {{ default (include "beavers-choice-agent-system.fullname" .) .Values.serviceAccount.name }}
{{- else -}}
    {{ default "default" .Values.serviceAccount.name }}
{{- end -}}
{{- end -}}

{{/*
PostgreSQL host
*/}}
{{- define "beavers-choice-agent-system.postgresql.host" -}}
{{- if .Values.postgresql.enabled -}}
{{- printf "%s-postgresql" .Release.Name -}}
{{- else -}}
{{- .Values.postgresql.external.host | quote -}}
{{- end -}}
{{- end -}}

{{/*
PostgreSQL port
*/}}
{{- define "beavers-choice-agent-system.postgresql.port" -}}
{{- if .Values.postgresql.enabled -}}
5432
{{- else -}}
{{- .Values.postgresql.external.port -}}
{{- end -}}
{{- end -}}

{{/*
Redis host
*/}}
{{- define "beavers-choice-agent-system.redis.host" -}}
{{- if .Values.redis.enabled -}}
{{- printf "%s-redis-master" .Release.Name -}}
{{- else -}}
{{- .Values.redis.external.host | quote -}}
{{- end -}}
{{- end -}}

{{/*
Redis port
*/}}
{{- define "beavers-choice-agent-system.redis.port" -}}
{{- if .Values.redis.enabled -}}
6379
{{- else -}}
{{- .Values.redis.external.port -}}
{{- end -}}
{{- end -}}

{{/*
Qdrant host
*/}}
{{- define "beavers-choice-agent-system.qdrant.host" -}}
{{- if .Values.qdrant.enabled -}}
{{- printf "%s-qdrant" .Release.Name -}}
{{- else -}}
{{- .Values.qdrant.external.host | quote -}}
{{- end -}}
{{- end -}}

{{/*
Qdrant port
*/}}
{{- define "beavers-choice-agent-system.qdrant.port" -}}
{{- if .Values.qdrant.enabled -}}
6333
{{- else -}}
{{- .Values.qdrant.external.port -}}
{{- end -}}
{{- end -}}