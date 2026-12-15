#!/bin/sh
# Uso: ./scripts/setup_branch_protection.sh [owner/repo]
# Requiere: gh CLI autenticado con permisos de admin sobre el repo.
set -eu
REPO="${1:-jypalacios/clinic-backend-python}"

protect_with_pr() {   # $1=rama  $2=aprobaciones requeridas
    echo "Protegiendo $1 (PR + $2 aprobación/es + check de flujo)..."
    gh api -X PUT "repos/${REPO}/branches/$1/protection" --input - <<JSON
{
  "required_status_checks": { "strict": true, "contexts": ["validate-promotion-flow"] },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "required_approving_review_count": $2,
    "dismiss_stale_reviews": true,
    "require_last_push_approval": true
  },
  "restrictions": null,
  "required_conversation_resolution": true,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
}

# staging: develop -> staging solo por PR con aprobación
protect_with_pr staging 1
# main: staging -> main MANUAL. Sigue exigiendo PR (y el check de origen staging),
# pero sin aprobaciones requeridas: lo abre y lo mergea una persona, nada automático.
protect_with_pr main 0

# develop: push directo permitido, pero sin force-push ni borrado
echo "Protegiendo develop (sin force-push / sin borrado)..."
gh api -X PUT "repos/${REPO}/branches/develop/protection" --input - <<JSON
{
  "required_status_checks": null,
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
echo "Listo."