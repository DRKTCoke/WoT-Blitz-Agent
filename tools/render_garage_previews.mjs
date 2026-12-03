// Bake WebP thumbnails from the exported garage GLBs on a local asset origin.
// node tools/render_garage_previews.mjs <WotbTools/frontend> <dataset URL> <new output>
import { createReadStream, readFileSync } from 'node:fs'
import { mkdir, writeFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import { stripTypeScriptTypes } from 'node:module'
import { resolve, sep } from 'node:path'
import { pathToFileURL } from 'node:url'

const [frontend, origin, out] = process.argv.slice(2)
if (!frontend || !origin || !out) throw new Error('Expected frontend directory, dataset URL, and output directory')
const three = resolve(frontend, 'node_modules/three')
const garageLighting = stripTypeScriptTypes(readFileSync(
  resolve(frontend, 'src/scene/tankViewer/garageLighting.ts'), 'utf8',
))
const { findChrome, launchChromeForCdp } = await import(pathToFileURL(resolve(frontend, 'scripts/browser-chrome.mjs')))
const base = origin.replace(/\/$/u, '')
const catalog = await (await fetch(base + '/garage/index.json')).json()
const server = createServer((req, res) => {
  if (req.url === '/') {
    res.setHeader('Content-Type', 'text/html')
    res.end('<!doctype html><script type="importmap">{"imports":{"three":"/build/three.module.js"}}</script>')
    return
  }
  if (req.url === '/garage-lighting.js') {
    res.setHeader('Content-Type', 'text/javascript')
    res.end(garageLighting)
    return
  }
  const path = resolve(three, '.' + req.url)
  if (!path.startsWith(three + sep) || !path.endsWith('.js')) {
    res.writeHead(404).end()
    return
  }
  const stream = createReadStream(path)
  stream.on('error', () => res.writeHead(404).end())
  stream.on('open', () => {
    res.setHeader('Content-Type', 'text/javascript')
    stream.pipe(res)
  })
})
await new Promise((done, fail) => server.once('error', fail).listen(0, '127.0.0.1', done))
let chrome
try {
  chrome = await launchChromeForCdp(findChrome())
  const { sessionId } = await chrome.openPage()
  const send = (method, args) => chrome.client.send(method, args, sessionId)
  const loaded = new Promise(done => chrome.client.on('Page.loadEventFired', (_, session) => {
    if (session === sessionId) done()
  }))
  await send('Page.enable', {})
  await send('Page.navigate', { url: 'http://127.0.0.1:' + server.address().port })
  await loaded
  const expression = `async (anchor, asset) => {
    const THREE = await import('/build/three.module.js')
    const { GLTFLoader } = await import('/examples/jsm/loaders/GLTFLoader.js')
    const { configureGarageLighting, loadGarageLightRig } = await import('/garage-lighting.js')
    const scene = new THREE.Scene()
    scene.background = new THREE.Color(0x627485)
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.15
    renderer.debug.onShaderError = (gl, program, vertexShader, fragmentShader) => {
      throw new Error([gl.getProgramInfoLog(program), gl.getShaderInfoLog(vertexShader),
        gl.getShaderInfoLog(fragmentShader)].filter(Boolean).join('\\n'))
    }
    const aniso = Math.min(16, renderer.capabilities.getMaxAnisotropy())
    const { scene: model, parser } = await new GLTFLoader().loadAsync(asset)
    const loadTexture = index => parser.getDependency('texture', index)
    await configureGarageLighting(model, loadTexture, aniso)
    const alignment = new THREE.Matrix4().compose(
      new THREE.Vector3(...anchor.translation),
      new THREE.Quaternion(...anchor.rotation).normalize(),
      new THREE.Vector3(...anchor.scale),
    ).invert()
    const lighting = await loadGarageLightRig(model, parser.json.asset?.extras?.wotbGarageLighting,
      loadTexture, anchor.translation, alignment, false)
    if (lighting?.environment) {
      scene.environment = lighting.environment
      scene.environmentIntensity = lighting.environmentIntensity
      scene.environmentRotation.copy(lighting.environmentRotation)
    } else {
      scene.add(new THREE.HemisphereLight(0xffffff, 0x746958, 1.45), new THREE.AmbientLight(0xffffff, 0.25))
      if (!lighting) {
        const sun = new THREE.DirectionalLight(0xffefd5, 2.5)
        sun.position.set(-5, 10, 8)
        scene.add(sun)
      }
    }
    model.applyMatrix4(alignment)
    scene.add(model)
    const camera = new THREE.PerspectiveCamera(50, 16 / 9, 0.1, 400)
    camera.position.set(-7, 3.8, 8)
    camera.lookAt(0, 1.25, 0)
    const bounds = new THREE.Box3().setFromObject(model)
    if (!bounds.isEmpty()) {
      const sphere = bounds.getBoundingSphere(new THREE.Sphere())
      camera.far = Math.max(camera.far, sphere.center.distanceTo(camera.position) + sphere.radius)
      camera.updateProjectionMatrix()
    }
    model.traverse(node => {
      if (!node.isMesh) return
      const materials = Array.isArray(node.material) ? node.material : [node.material]
      for (const material of materials) {
        for (const texture of [material.map, material.normalMap, material.aoMap, material.roughnessMap, material.metalnessMap]) {
          if (texture) texture.anisotropy = aniso
        }
      }
    })
    renderer.setSize(480, 270, false)
    renderer.render(scene, camera)
    if (!renderer.info.render.triangles) throw new Error('No rendered triangles')
    const image = renderer.domElement.toDataURL('image/webp', 0.86)
    lighting?.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
    return image
  }`
  await mkdir(out)
  for (const scene of catalog.scenes) {
    if (!/^[-_a-z0-9]+$/u.test(scene.id)) throw new Error('Invalid garage ID')
    const { result, exceptionDetails } = await send('Runtime.evaluate', {
      expression: `(${expression})(${JSON.stringify(scene.anchor)}, ${JSON.stringify(base + '/garage/' + scene.file)})`,
      awaitPromise: true,
      returnByValue: true,
    })
    const prefix = 'data:image/webp;base64,'
    if (!result.value?.startsWith(prefix)) throw new Error(exceptionDetails?.exception?.description ?? 'Thumbnail render failed')
    await writeFile(resolve(out, scene.id + '.webp'), Buffer.from(result.value.slice(prefix.length), 'base64'))
    console.log(scene.id)
  }
} finally {
  await chrome?.close()
  server.close()
}
