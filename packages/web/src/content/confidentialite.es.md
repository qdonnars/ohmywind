# Política de privacidad

*Esta página es una traducción. En caso de discrepancia, la versión francesa
([/confidentialite](/confidentialite)) es la referencia.*

*Última actualización: 23 de diciembre de 2026*

OhMyWind es un planificador de navegación a vela de código abierto, disponible en
[ohmywind.fr](https://ohmywind.fr) y en forma de aplicación móvil. El responsable del
tratamiento es la asociación Libramer (asociación sin ánimo de lucro de derecho francés,
ley de 1901, RNA W751285736), con domicilio social en 51 rue Fondary, 75015 París,
Francia. Para cualquier pregunta relativa a esta política:
[contact@ohmywind.fr](mailto:contact@ohmywind.fr).

El principio general: **OhMyWind no intenta saber quién es usted**. No hay cuentas de
usuario ni herramienta de medición de audiencia. Lo que la aplicación envía sirve
para responder a la solicitud en curso. Solo se guardan dos cosas, ambas descritas más
abajo: los avisos sobre las corrientes que usted decide enviarnos y los registros
técnicos.

## Lo que la aplicación no hace

- Ninguna cuenta, ningún registro, ningún identificador.
- Ninguna cookie de seguimiento, ningún rastreador publicitario.
- Ningún SDK de analítica, de medición de audiencia ni de informe de fallos.
- Ninguna reventa ni cesión comercial de datos, a nadie.

## Datos tratados

### Posición geográfica

Si usted lo autoriza, su posición sirve para centrar el mapa, mostrar las previsiones en
ese lugar y ordenar los lugares cercanos durante una búsqueda. Se transmite a los
servicios indicados a continuación durante el tiempo necesario para responder a la
solicitud. No la conservamos, salvo redondeada en un aviso que usted nos envía (véase
más abajo); sus coordenadas pueden figurar,
durante 7 días como máximo, en el registro técnico del servicio de reenvío descrito más
abajo. El permiso es opcional y revocable en cualquier
momento en los ajustes de su navegador o de su teléfono.

### Planes de navegación y ajustes

Sus spots, puntos de paso, polares de barco y preferencias se almacenan **localmente en
su dispositivo** (almacenamiento local del navegador o de la aplicación). Borrar los
datos del sitio en su navegador (o los datos de la aplicación en los ajustes de su
teléfono) lo elimina todo.

Lo que sale de su dispositivo, y para qué:

- **Un lugar abierto en el mapa**, o su posición si usted la ha autorizado: sus
  coordenadas se envían a Open-Meteo para las previsiones, y al backend de OhMyWind para
  la línea de costa, la marea y las corrientes.
- **Una ruta que usted estima o compara**: sus coordenadas se envían a Open-Meteo y al
  backend de OhMyWind para las previsiones, la marea y las corrientes a lo largo del
  recorrido. Para una estimación de travesía, el backend recibe además la fecha de
  salida o de llegada, el barco (tipo de barco o polar), el coeficiente de rendimiento y
  los modelos elegidos, y realiza el cálculo en memoria.

### Con un asistente de IA

Si utiliza OhMyWind desde un asistente (Claude, ChatGPT, Vibe u otro), es el asistente quien
nos escribe, no su dispositivo. Envía al backend de OhMyWind lo necesario para responder: los
lugares o los puntos de paso, las fechas, el barco (tipo de barco o polar) y los límites que
usted le ha dado, como el calado, la altura de las olas o la navegación nocturna. No pedimos
ni su nombre, ni su cuenta, ni su conversación. El cálculo se realiza en memoria, como para
la aplicación.

La respuesta vuelve al asistente. Lo que usted le escribe, y lo que este conserva, depende de
la política de privacidad de su editor.

### Sus avisos sobre las corrientes

En la página «Su aviso», puede decirnos lo que ha visto de la corriente en un lugar. Nada
sale hasta que usted pulsa «Enviar». Entonces recibimos, y guardamos:

- sus respuestas, con la velocidad y el detalle si los añade;
- el lugar y la hora de los que habla. Si ese lugar es su propia posición, se redondea a un
  kilómetro aproximadamente antes de salir de su dispositivo;
- lo que la aplicación anunciaba allí, desde seis horas antes hasta seis horas después;
- la versión y el idioma de la aplicación.

No añadimos ni su nombre, ni su dirección IP, ni su ruta, ni su barco, ni ningún
identificador de su dispositivo. No escriba nada personal en el detalle. Estos avisos sirven
para comprobar nuestras corrientes y no se transmiten a nadie más.

Se guardan **doce meses** y después se borran automáticamente, en un espacio privado alojado
por Hugging Face en Estados Unidos. Cada aviso lleva un número elegido al azar, que se
muestra tras el envío: escriba a [contact@ohmywind.fr](mailto:contact@ohmywind.fr) con ese
número para leerlo o hacerlo borrar antes. Sin el número, no podemos saber qué aviso es el
suyo.

Sin conexión, su aviso espera en su dispositivo y se envía la próxima vez que abra la
aplicación con conexión. Si no ha podido salir en cuatro semanas, se descarta.

## Registros técnicos

El backend de OhMyWind escribe una línea por solicitud: el método, la ruta de acceso sin
sus parámetros (por ejemplo `/api/v1/passage`), el estado de la respuesta, su duración,
su tamaño y una huella corta calculada a partir de la dirección de quien llama, que solo
sirve para detectar un abuso. Esta huella depende de una clave elegida al azar cada día y
nunca escrita: no permite recuperar la dirección ni seguir a quien llama de un día a otro.
Nunca escribe en ella una dirección IP, coordenadas, texto
de búsqueda ni una ruta. Para limitar el número de solicitudes por minuto, la dirección
se guarda en memoria durante ese límite, sin escribirse en ningún sitio. Para los avisos
sobre las corrientes, limitados por día, solo se guarda en memoria durante 24 horas una
huella de la dirección, inservible en otro lugar.

El servicio de reenvío situado delante del backend, operado por Cloudflare, guarda
durante 7 días como máximo un registro técnico de cada solicitud: la dirección web
solicitada, completa, e información técnica sobre quien llama facilitada por
Cloudflare, que puede incluir su dirección IP. En las solicitudes de línea de costa,
marea y corrientes en torno a un lugar, esta dirección web contiene las coordenadas del
lugar. El contenido de las solicitudes no figura en él: los puntos de paso, la fecha y
el barco de una estimación nunca aparecen. Este registro sirve para diagnosticar averías
y no se utiliza para nada más; se borra por sí solo.

## Servicios de terceros

Para funcionar, la aplicación recurre a los siguientes servicios. Como en cualquier
petición de Internet, cada uno de ellos ve su dirección IP; la tabla indica los datos de
aplicación que se transmiten además.

| Servicio | Datos transmitidos | Finalidad |
| --- | --- | --- |
| [Cloudflare](https://www.cloudflare.com/privacypolicy/) | Peticiones al sitio y al backend de OhMyWind; registro de las peticiones reenviadas, 7 días como máximo (véase «Registros técnicos») | Alojamiento del sitio; reenvío al backend |
| Backend de OhMyWind, alojado por [Hugging Face](https://huggingface.co/privacy) | Coordenadas de los lugares abiertos y de las rutas consultadas; en una estimación, puntos de paso, fecha, barco y ajustes; sus avisos sobre las corrientes, guardados doce meses (véase «Sus avisos sobre las corrientes») | Línea de costa, marea y corrientes; cálculo del plan de travesía; comprobación de las corrientes |
| [Open-Meteo](https://open-meteo.com/en/terms) (forecast, marine, geocoding) | Coordenadas de los lugares y rutas consultados; texto de sus búsquedas de lugares, si Photon no responde | Previsiones de viento, olas y mareas; búsqueda de lugares de reserva |
| [Photon (Komoot)](https://photon.komoot.io) | Texto de sus búsquedas de lugares y, si se conoce, una posición redondeada (la suya si usted la ha autorizado, o un punto del mapa mostrado) | Búsqueda de lugares, ordenados por proximidad |
| [Nominatim / OpenStreetMap](https://osmfoundation.org/wiki/Privacy_Policy) | Coordenadas del punto donde usted crea un spot; zona del mapa mostrada, en los raros dispositivos que no pueden mostrar el mapa base habitual | Nombre del lugar (geocodificación inversa); mapa base de reserva |
| [OpenFreeMap](https://openfreemap.org/privacy/) | Zona del mapa mostrada | Mapas base (teselas) |
| [OpenSeaMap](https://www.openseamap.org/index.php?id=imprint) | Zona del mapa mostrada, cuando la capa de balizamiento está activa | Balizamiento superpuesto (boyas, balizas, faros) |
| [Ko-fi](https://more.ko-fi.com/privacy) | Nada, salvo si usted hace clic voluntariamente en el enlace de apoyo | Donaciones |

Estos servicios son encargados del tratamiento técnicos independientes, regidos por sus
propias políticas de privacidad (enlaces en la tabla). Algunos están operados por
empresas establecidas fuera de la Unión Europea, en particular Cloudflare y Hugging Face,
en Estados Unidos.

Las fuentes tipográficas se sirven desde ohmywind.fr: mostrar una página no envía
ninguna petición a Google Fonts y, por tanto, ninguna dirección IP.

## Permisos de la aplicación móvil

La aplicación móvil solicita un único permiso: la **ubicación**, delegada al sitio web
para los usos descritos más arriba. Es opcional: la aplicación funciona sin él, y en ese
caso basta con buscar un lugar manualmente.

## Sus derechos

De conformidad con el RGPD, usted dispone de derechos de acceso, rectificación,
oposición y supresión. Un aviso sobre las corrientes se lee o se borra a petición suya, con su
número. Por lo demás, OhMyWind no tiene cuentas y el registro del servicio de reenvío se
borra por sí solo en 7 días como máximo: lo esencial se ejerce directamente en su
dispositivo, borrando los datos del sitio o de la aplicación. Para cualquier pregunta o
solicitud: [contact@ohmywind.fr](mailto:contact@ohmywind.fr).

## Evolución de esta política

Toda modificación se publicará en esta página, con la actualización de la fecha que
figura al principio del documento.
