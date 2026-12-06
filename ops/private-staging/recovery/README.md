# Recuperación operativa para Support Tickets (solo staging)

Este paquete se apila en #21 (infraestructura `4dfb90fc712a79f77fba54512f4418a9e7ced285`). La aplicación usa backend #15 `95ed55ef28dba94a2e95c33b59131f95df84da3c` y frontend #20 `7c62bff5eacdf7a1514ed31a839aef4c89b0c9d5`. No actives la unidad de este PR junto a la unidad transitoria que actualmente ocupa 18502. No se autoriza ningún cambio de producción ni un reinicio del VPS compartido.

## Evidencia obtenida de staging

- La copia PostgreSQL de pruebas se verificó por SHA-256 y restauró en otro contenedor, PostgreSQL oficial 16 fijado por digest, sin red ni puertos publicados. Se restauraron 2 organizaciones, 3 identidades sintéticas y 5 tickets. La identidad de base de la API, sin privilegios para saltarse el aislamiento, vio 2 tickets en una organización y 3 en la otra; no pudo leer un ticket de la primera desde la segunda y no vio filas sin organización. El ensayo completo de copia y verificación tardó 4 segundos en este VPS; no es un compromiso para producción.
- Reinicio controlado **del proceso del panel existente**, no del VPS: cambio de PID y recuperación de salud de panel, API y Keycloak en 2 segundos. No es una prueba de arranque de host.
- La nueva unidad pasa `systemd-analyze verify`. El verificador de dependencias leyó el staging efectivo, sin revelar secretos. La unidad nueva no está instalada ni iniciada por este PR.

## Ensayo de arranque y reversión de la unidad nueva

1. Verifica el SHA exacto aprobado para staging. Guarda el estado del proceso transitorio, la imagen actual de API y el plan de reversión. Comprueba que hay acceso por Tailscale y material de recuperación bajo custodia separada. No copies claves de recuperación al VPS ni al repositorio.
2. Instala la unidad y su precheck como archivos de solo escritura de root. Conserva el frontend verificado en `/opt/jadel-support-staging-frontend` y las credenciales de staging en sus archivos protegidos; systemd las lee con LoadCredential. No habilites la unidad todavía. El panel sigue ligado a `127.0.0.1:18502`.
3. En una ventana exclusiva de staging, detén solo el panel transitorio, arranca la unidad candidata y repite las comprobaciones HTTPS, login y aislamiento de las dos organizaciones. Ensaya la parada y el arranque de la unidad. Si falla, detén y deshabilita la candidata y vuelve a iniciar **solo** la unidad transitoria anterior con las mismas credenciales de staging. Verifica que no quede otra aplicación escuchando en el puerto.
4. Solo después de ese ensayo considera habilitar la candidata al arranque de staging. Cuando reinicia OpenBao permanece sellado hasta ser desbloqueado por un custodio mediante el procedimiento aprobado. El panel no arranca si OpenBao, Keycloak o la API no devuelven HTTP 200 en sus rutas de salud previstas. No configures autodesbloqueo ni reinicies el host mientras éste sea compartido con producción. Probar un arranque completo requiere un host aislado o una ventana de mantenimiento expresa para el VPS.

## Antes de producir un candidato de promoción

- Integrar y verificar un único SHA con imagen, dependencias y frontend correspondientes; este PR permanece apilado y no es candidato de producción.
- Definir superficie de acceso, custodia de secretos y renovación TLS para producción sin reutilizar los secretos, claves y datos ficticios de staging.
- Acreditar protección efectiva del entorno, CI del SHA, revisión independiente, prueba de arranque y restauración, procedimiento de reversión y aprobación específica de la promoción.
