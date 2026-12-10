## ¿Qué cambia y por qué?
<!-- Describe el cambio y el problema que resuelve. Enlaza el ticket: Closes #123 -->

## Tipo de cambio
- [ ] feat: funcionalidad nueva (sube MINOR)
- [ ] fix: corrección de error (sube PATCH)
- [ ] feat!/fix!: cambio incompatible (sube MAJOR)
- [ ] chore/docs/refactor/test/ci: sin impacto en la versión

## Impacto por capa
- [ ] Base de datos (migración Alembic incluida)
- [ ] Backend (modelos, schemas, endpoints)
- [ ] Frontend (pantallas, cliente OpenAPI regenerado)

## Checklist
- [ ] La migración es aditiva (expand/contract), no borra ni renombra nada en uso
- [ ] `alembic upgrade head` y `alembic check` pasan en local
- [ ] Probé `downgrade` si aplica
- [ ] Cliente TypeScript regenerado y sin diferencias pendientes
- [ ] Tests nuevos o actualizados
- [ ] Funcionalidad nueva protegida con feature flag (si aplica)

## Cómo probarlo en DEV
<!-- Pasos concretos para el revisor -->

## Capturas (si hay cambios visuales)