# Componentes y datos de terceros

- **Modelo del brazo 6R.** `config/robots/antropomorfico_6r.toml` usa cotas, límites, masas e inercias del paquete [`abb_irb120_support`](https://github.com/ros-industrial/abb) de ROS-Industrial (M. Culleton, K. Kelly, L. Armstrong), licencia [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). Cambios: se pasaron a TOML, se añadió una herramienta y se estimaron los motores. No se incluyen sus mallas.
- **Marcas.** ABB, IRB, Dynamixel, ROBOTIS y Raspberry Pi pertenecen a sus dueños. Este proyecto no está afiliado a ellos.
- **three.js 0.188** (© autores de three.js, licencia [MIT](https://github.com/mrdoob/three.js/blob/dev/LICENSE)). Va incluido dentro de `docs/interactivo/lab.js`; el aviso completo está en [`docs/interactivo/LICENCIA_THREE.txt`](docs/interactivo/LICENCIA_THREE.txt).
- **Bibliotecas** (se instalan aparte y conservan su licencia): NumPy, scikit-learn, PySide6 (LGPL), pyqtgraph, PyOpenGL, paho-mqtt, dynamixel-sdk, OpenCV y, opcionales, PyBullet y MuJoCo. Si distribuye el ejecutable, incluya también los avisos de esas licencias.
