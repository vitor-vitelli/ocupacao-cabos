// Visualizador 3D do modelo (GLB gerado a partir do IFC; um nó por elemento, nome = GlobalId)
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const RE_GUID = /^[0-9A-Za-z_$]{22}/;

export class Visualizador {
  constructor(el, aoSelecionar) {
    this.el = el;
    this.aoSelecionar = aoSelecionar;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    el.appendChild(this.renderer.domElement);
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xe4e8e5);
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.05, 20000);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8899aa, 2.4));
    const luz = new THREE.DirectionalLight(0xffffff, 1.3);
    luz.position.set(40, 80, 30);
    this.scene.add(luz);
    this.malhas = new Map();      // guid -> [Mesh]
    this.materiais = new Map();
    this.ray = new THREE.Raycaster();
    let ini = null;
    const cv = this.renderer.domElement;
    cv.addEventListener('pointerdown', e => { ini = [e.clientX, e.clientY]; });
    cv.addEventListener('pointerup', e => {
      if (ini && Math.hypot(e.clientX - ini[0], e.clientY - ini[1]) < 5) this._clique(e);
      ini = null;
    });
    new ResizeObserver(() => this._redimensionar()).observe(el);
    const loop = () => { requestAnimationFrame(loop); this.controls.update(); this.renderer.render(this.scene, this.camera); };
    loop();
  }

  _redimensionar() {
    const w = this.el.clientWidth, h = this.el.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  async carregar(urls) {
    // um GLB por arquivo IFC do projeto; todos foram gravados com a mesma origem, então só se somam
    const carregador = new GLTFLoader();
    const cenas = await Promise.all([].concat(urls).map(u => carregador.loadAsync(u).then(g => g.scene)));
    if (this.raiz) this.scene.remove(this.raiz);
    this.raiz = new THREE.Group();
    cenas.forEach(c => this.raiz.add(c));
    this.raiz.rotation.x = -Math.PI / 2;           // IFC é Z para cima
    this.scene.add(this.raiz);
    this.malhas.clear();
    this.raiz.traverse(o => {
      if (!o.isMesh) return;
      let n = o, guid = null;
      while (n && !guid) { const m = (n.name || '').match(RE_GUID); if (m) guid = m[0]; n = n.parent; }
      if (!guid) return;
      o.userData.guid = guid;
      if (!this.malhas.has(guid)) this.malhas.set(guid, []);
      this.malhas.get(guid).push(o);
    });
    this.enquadrar();
    return this.malhas.size;
  }

  enquadrar(guids) {
    if (!this.raiz) return;
    const caixa = new THREE.Box3();
    if (guids && guids.length) guids.forEach(g => (this.malhas.get(g) || []).forEach(m => caixa.expandByObject(m)));
    else caixa.setFromObject(this.raiz);
    if (caixa.isEmpty()) return;
    this._redimensionar();
    const c = caixa.getCenter(new THREE.Vector3());
    const r = caixa.getSize(new THREE.Vector3()).length() / 2 || 1;
    const fov = THREE.MathUtils.degToRad(this.camera.fov) / 2;
    const dist = r / Math.sin(Math.min(fov, Math.atan(Math.tan(fov) * this.camera.aspect))) * 1.05;
    this.controls.target.copy(c);
    this.camera.position.copy(c).add(new THREE.Vector3(0.55, 0.6, 0.6).normalize().multiplyScalar(dist));
    this.camera.near = Math.max(dist / 1000, 0.01); this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();
  }

  _mat(cor, opac) {
    const k = cor + '|' + opac;
    if (!this.materiais.has(k)) {
      this.materiais.set(k, new THREE.MeshStandardMaterial({
        color: cor, flatShading: true, transparent: opac < 1, opacity: opac, depthWrite: opac >= 1,
        roughness: 0.75, metalness: 0.05, side: THREE.DoubleSide,
      }));
    }
    return this.materiais.get(k);
  }

  // fn(guid) -> {cor:'#rrggbb', opac:0..1, visivel:bool}
  colorir(fn) {
    for (const [g, ms] of this.malhas) {
      const s = fn(g) || { cor: '#bbbbbb', opac: 1 };
      ms.forEach(m => { m.material = this._mat(s.cor, s.opac ?? 1); m.visible = s.visivel !== false; });
    }
  }

  _clique(e) {
    if (!this.raiz) return;
    const r = this.renderer.domElement.getBoundingClientRect();
    const p = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    this.ray.setFromCamera(p, this.camera);
    const alvos = [];
    this.malhas.forEach(ms => ms.forEach(m => { if (m.visible && m.material.opacity > 0.3) alvos.push(m); }));
    const hit = this.ray.intersectObjects(alvos, false)[0];
    this.aoSelecionar(hit ? hit.object.userData.guid : null);
  }
}
