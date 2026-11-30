# Buscador Personal de Alquileres · CABA

Buscador automático diario y aplicación móvil PWA (**$0/mes**, sin APIs ni suscripciones pagas) para encontrar alquileres permanentes de **3 ambientes (2 dormitorios reales)** en **Congreso, San Nicolás, Recoleta y Microcentro**, priorizando cercanía a pie al **Teatro Colón** (`Libertad 621`) y al **Palacio Libertad** (`Sarmiento 151`), hasta **$950.000 ARS/mes** (alquiler + expensas).

---

## Arquitectura gratuita elegida ($0/mes) y límites verificados

1. **Interfaz móvil PWA (`web/`) — GitHub Pages (gratis)**
   - Sitio estático construido con **React 19 + Meta Astryx + tokens OKLCH** (inspiración *Impeccable*).
   - *Límite gratuito:* repositorios públicos en GitHub Pages son ilimitados para uso personal (100 GB ancho de banda/mes). Si preferís repositorio privado gratis, se puede publicar en **Cloudflare Pages** con el mismo `npm run build` (`web/dist`) y costo $0.
2. **Búsqueda automática diaria (`scraper/`) — GitHub Actions (gratis)**
   - Cron diario a las **09:00 hs de Buenos Aires** (`0 12 * * *` UTC) incluso con tu computadora apagada.
   - *Límite gratuito:* 2.000 minutos/mes en repositorios privados (o minutos ilimitados en repositorios públicos). Cada corrida con caché geográfica tarda ~15–30 segundos (~15 min/mes en total).
3. **Ubicación oficial y rutas peatonales reales — USIG GCBA + FOSSGIS OSRM Foot (gratis, sin clave)**
   - **USIG GCBA (`servicios.usig.buenosaires.gob.ar` y `ws.usig.buenosaires.gob.ar`)**: normaliza direcciones y valida el **barrio oficial** en CABA (descarta automáticamente resultados fuera de CABA como *San Nicolás de los Arroyos*).
   - **FOSSGIS OSRM Foot (`routing.openstreetmap.de/routed-foot`)**: calcula recorridos **peatonales reales** en minutos y metros. Si falla alguna consulta, cae a estimación por grilla urbana y la etiqueta explícitamente como estimada.
4. **Mail diario — Gmail SMTP con Contraseña de aplicación (gratis)**
   - Hasta 500 correos/día gratis. Se guarda `SMTP_USER`, `SMTP_APP_PASSWORD` y `EMAIL_TO` en **GitHub Secrets** (nunca en el código).
5. **Sincronización en pareja (`apps-script/sync.gs`) — Google Apps Script (opcional, gratis)**
   - *Por qué NO se usó Apps Script para scrapear:* Google Apps Script tiene límite de **6 minutos por ejecución**, IPs de datacenter que suelen ser bloqueadas por portales inmobiliarios y UI limitada dentro de un `iframe`.
   - *Para qué SÍ sirve:* como micro-API de ~50 líneas que guarda `Me interesa` / `Descartar` en `PropertiesService` con un PIN compartido, para que vos y tu pareja vean las mismas marcas en el celular sin cuentas ni costos.

---

## Estado honesto de las fuentes evaluadas

| Portal | Estado | Cómo se maneja |
|---|---|---|
| **Zonaprop** | Integrada (`ok`) | Lectura respetuosa de JSON SSR + fichas detalle en ARS ≤ $950.000 |
| **Mercado Libre Inmuebles** | Integrada (`ok`) | Búsqueda web SSR en ARS ≤ $950.000 + fichas detalle (la API pública sin token devuelve 403) |
| **Inmoclick** | Integrada (`ok`) | HTML SSR + JSON-LD en Recoleta, San Nicolás y Congreso |
| **Mudafy** | Integrada (`ok`) | JSON-LD `ItemList` + fichas detalle filtradas por barrio oficial CABA |
| **Argenprop** | No integrada (`blocked`) | Protegida por AWS WAF JS (`HTTP 202`, plataforma `sosiva451.com`); link manual directo en la app |
| **Buscainmueble** | No integrada (`blocked`) | Comparte plataforma `sosiva451.com` con AWS WAF; link manual directo en la app |
| **Inmuebles Clarín** | No integrada (`blocked`) | Comparte plataforma `sosiva451.com` con AWS WAF; link manual directo en la app |
| **Properati** | No integrada (`blocked`) | Responde `HTTP 401 Access Denied` |
| **RE/MAX Argentina** | No integrada (`blocked`) | SPA cuya API (`api-ar.redremax.com`) devuelve `HTTP 403` |
| **Cabaprop** | No integrada (`not_integrated`) | Next.js cliente sin endpoint público ni listado SSR |
| **SoloDueños** | No integrada (`not_integrated`) | SPA con Supabase privado sin feed público |
| **En Buenos Aires** | No integrada (`error`) | Timeout de conexión |
| **BienesOnline** | No integrada (`not_integrated`) | Redirige a `bienesonline.ai` sin ruta de búsqueda estable |

---

## Cómo activar todo en la nube (paso a paso)

### 1. Subir el código a GitHub y activar GitHub Pages
1. Creá un repositorio en GitHub (ej. `alquileres-caba`).
2. Subí este proyecto (`git remote add origin ... && git push -u origin main`).
3. En GitHub: **Settings -> Pages -> Source: GitHub Actions**.
4. Listo: el workflow `Publicar PWA en GitHub Pages` publica la web móvil automáticamente.

### 2. Activar el correo diario automático (9:00 AM Buenos Aires)
1. En tu cuenta de Google, activá la verificación en 2 pasos y creá una **Contraseña de aplicación** para "Correo".
2. En tu repositorio de GitHub, entrá a **Settings -> Secrets and variables -> Actions**:
   - **Secrets**:
     - `SMTP_USER`: tu Gmail remitente.
     - `SMTP_APP_PASSWORD`: la contraseña de 16 caracteres (sin espacios).
     - `EMAIL_TO`: destinatario (por defecto tu mismo mail; podés poner varios separados por coma).
   - **Variables**:
     - `ENABLE_EMAIL_ALERTS`: `true`
     - `APP_PUBLIC_URL`: la URL publicada de GitHub Pages (para tener el botón directo en el mail).

### 3. Activar sincronización entre los dos celulares (opcional, $0)
1. Entrá a [script.google.com](https://script.google.com) -> **Nuevo proyecto**.
2. Pegá el contenido de [`apps-script/sync.gs`](apps-script/sync.gs).
3. En **Configuración del proyecto -> Propiedades del script**, agregá `SHARED_PIN` con la clave que elijan.
4. **Implementar -> Nueva implementación -> Aplicación web** (*Ejecutar como: Yo*, *Acceso: Cualquier persona*).
5. Copiá la URL `/exec`, abrila una vez desde la app en **"Fuentes y Sync"**, guardala y tocá **"Copiar link para mi pareja"** para enviárselo por WhatsApp.

---

## Comandos locales útiles

```bash
# Correr tests unitarios e integración
python -m pytest -v

# Ejecutar una búsqueda manual y generar vista previa del mail
python -m scraper.run --preview-email

# Levantar la interfaz web en desarrollo
cd web && npm run dev
```
