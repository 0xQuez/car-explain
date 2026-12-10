import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Html, MeshReflectorMaterial, OrbitControls, useGLTF, ContactShadows } from '@react-three/drei'
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import kb from './data/kb.json'

const CAR_LENGTH = 4.93
const LIFT = 0.055
const CLUSTER_ID = 'engine-bay'
const FAN: Record<string, [number, number, number]> = {
  engine: [0.00, 0.14, 0.34],
  ignition: [-0.58, 0.18, -0.04],
  electrical: [-0.62, 0.00, 0.24],
  cooling: [0.56, -0.04, 0.34],
}

type Bounds = { w: number; h: number; l: number }
type System = (typeof kb.systems)[number]
type Parts = { hood: THREE.Object3D | null; trunk: THREE.Object3D | null; wheel: { fx: number; fy: number; fz: number } | null }

const glowTexture = (() => {
  const size = 128
  const c = document.createElement('canvas')
  c.width = c.height = size
  const ctx = c.getContext('2d')!
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  g.addColorStop(0, 'rgba(255,255,255,1)')
  g.addColorStop(0.25, 'rgba(255,255,255,0.55)')
  g.addColorStop(0.55, 'rgba(160,190,255,0.16)')
  g.addColorStop(1, 'rgba(120,160,255,0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, size, size)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
})()

/* The GLB ships no animations and the doors are welded into the body shell, but the
   hood and trunk lids are separate nodes under RootNode. Re-parent each lid into a
   pivot at its cabin-side edge, then rotate: zero geometry work, real motion. */
function Car({ onBounds, onParts, mode }: {
  onBounds: (b: Bounds) => void
  onParts: (p: Parts) => void
  mode: 'showroom' | 'cockpit'
}) {
  const { scene } = useGLTF('/models/e60.glb')
  const box = useMemo(() => new THREE.Box3().setFromObject(scene), [scene])
  const size = useMemo(() => box.getSize(new THREE.Vector3()), [box])
  const center = useMemo(() => box.getCenter(new THREE.Vector3()), [box])
  const sideways = size.x > size.z
  const scale = CAR_LENGTH / (sideways ? size.x : size.z)

  useEffect(() => {
    scene.traverse((o) => {
      const m = o as THREE.Mesh
      if (m.isMesh) { m.castShadow = true; m.receiveShadow = true }
    })
    onBounds({ w: (sideways ? size.z : size.x) * scale, h: size.y * scale, l: CAR_LENGTH })
  }, [scene, size, scale, sideways, onBounds])

  useEffect(() => {
    scene.updateMatrixWorld(true)
    const carCentre = new THREE.Box3().setFromObject(scene).getCenter(new THREE.Vector3())

    /* Part names sit under an unnamed group, so pick lids by name and keep only the
       topmost match, then hinge them inside whatever parent they actually live in. */
    const build = (token: string): THREE.Object3D | null => {
      const all: THREE.Object3D[] = []
      scene.traverse((o) => { if (o.name.toLowerCase().includes(token)) all.push(o) })
      const tops = all.filter((o) => !o.parent?.name.toLowerCase().includes(token))
      if (!tops.length || !tops[0].parent) return null
      const container = tops[0].parent

      const lid = new THREE.Box3()
      tops.forEach((t) => lid.expandByObject(t))
      /* The hinge axis must run across the CAR, not across the lid. A hood is wider
         than it is long, so picking the lid's longer side made it swing out sideways. */
      const longIsX = size.x >= size.z
      const key: 'x' | 'z' = longIsX ? 'x' : 'z'          // fore-aft axis of the car
      /* Hinge on the edge nearest the cabin: the outer edge is the one that lifts. */
      const atMin = Math.abs(lid.min[key] - carCentre[key]) < Math.abs(lid.max[key] - carCentre[key])
      const hinge = lid.getCenter(new THREE.Vector3())
      hinge[key] = atMin ? lid.min[key] : lid.max[key]

      const pivot = new THREE.Object3D()
      pivot.position.copy(container.worldToLocal(hinge.clone()))
      const parentQ = new THREE.Quaternion()
      container.getWorldQuaternion(parentQ)
      /* Rotation axis = across the car (the other horizontal axis). */
      const worldAxis = longIsX ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0)
      pivot.userData.axis = worldAxis.clone().applyQuaternion(parentQ.invert()).normalize()
      /* Direction that lifts the free edge: pick the sign whose cross product points up. */
      const rDir = new THREE.Vector3()
      rDir[key] = atMin ? 1 : -1
      const lift = new THREE.Vector3().crossVectors(worldAxis, rDir).y
      pivot.userData.sign = lift > 0 ? 1 : -1
      pivot.userData.angle = 0
      container.add(pivot)
      tops.forEach((t) => pivot.attach(t))
      return pivot
    }

    const hood = build('hooda')
    const trunk = build('trunk')

    /* Aim the seated camera at the real wheel rather than at guessed coordinates. */
    let wheel: { fx: number; fy: number; fz: number } | null = null
    const sw: THREE.Object3D[] = []
    scene.traverse((o) => { if (/steering/i.test(o.name)) sw.push(o) })
    if (sw.length) {
      scene.updateMatrixWorld(true)
      const wb = new THREE.Box3()
      sw.forEach((o) => wb.expandByObject(o))
      const c = wb.getCenter(new THREE.Vector3())
      const car = new THREE.Box3().setFromObject(scene)
      const cs = car.getSize(new THREE.Vector3())
      wheel = {
        fx: (c.x - car.min.x) / cs.x,
        fy: (c.y - car.min.y) / cs.y,
        fz: (c.z - car.min.z) / cs.z,
      }
      ;(window as any).__wheel = wheel
    }
    onParts({ hood, trunk, wheel })
    ;(window as any).__parts = {
      hood: hood ? { sign: hood.userData.sign, parent: hood.parent?.name ?? '' } : null,
      trunk: trunk ? { sign: trunk.userData.sign } : null,
    }
  }, [scene, onParts])

  useEffect(() => {
    const clear = mode === 'cockpit'
    scene.traverse((o) => {
      const m = o as THREE.Mesh
      if (!m.isMesh) return
      const mat = m.material as THREE.MeshStandardMaterial
      const tag = `${mat?.name ?? ''} ${m.name}`
      if (!/glass|window/i.test(tag) || !mat) return
      if (clear) {
        if (!mat.userData.origGlass) {
          mat.userData.origGlass = { t: mat.transparent, o: mat.opacity, d: mat.depthWrite }
        }
        mat.transparent = true
        mat.opacity = 0.18
        mat.depthWrite = false
        mat.needsUpdate = true
      } else if (mat.userData.origGlass) {
        const g = mat.userData.origGlass as { t: boolean; o: number; d: boolean }
        mat.transparent = g.t
        mat.opacity = g.o
        mat.depthWrite = g.d
        mat.needsUpdate = true
      }
    })
  }, [scene, mode])

  return (
    <group rotation={[0, sideways ? Math.PI / 2 : 0, 0]}>
      <primitive object={scene} scale={scale}
        position={[-center.x * scale, -box.min.y * scale + LIFT, -center.z * scale]} />
    </group>
  )
}

function Lids({ parts, hood, trunk }: { parts: Parts; hood: boolean; trunk: boolean }) {
  useFrame((_, dt) => {
    const step = Math.min(1, dt * 4)
    const swing = (key: 'hood' | 'trunk', open: boolean, max: number) => {
      const p = parts[key]
      if (!p) return
      const goal = (open ? max : 0) * (p.userData.sign as number)
      p.userData.angle += (goal - (p.userData.angle as number)) * step
      p.quaternion.setFromAxisAngle(p.userData.axis as THREE.Vector3, p.userData.angle as number)
    }
    swing('hood', hood, 1.0)
    swing('trunk', trunk, 0.9)
  })
  return null
}

function Pin({ active, hover, onOver, onOut, onClick, label, size = 1 }: {
  active: boolean; hover: boolean; onOver: () => void; onOut: () => void; onClick: () => void
  label: string; size?: number
}) {
  const big = active || hover
  return (
    <group scale={size}>
      <sprite scale={big ? 0.42 : 0.32} renderOrder={997}>
        <spriteMaterial map={glowTexture} color={active ? '#7ea8ff' : '#cfe0ff'} transparent
          opacity={big ? 1 : 0.62} blending={THREE.AdditiveBlending}
          depthWrite={false} depthTest={false} toneMapped={false} />
      </sprite>
      <mesh renderOrder={999} onPointerOver={(e) => { e.stopPropagation(); onOver() }}
        onPointerOut={onOut} onClick={(e) => { e.stopPropagation(); onClick() }}>
        <sphereGeometry args={[big ? 0.026 : 0.017, 16, 16]} />
        <meshBasicMaterial color={active ? '#3d7bff' : '#ffffff'} toneMapped={false}
          transparent opacity={big ? 1 : 0.72} depthWrite={false} depthTest={false} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} renderOrder={998}>
        <ringGeometry args={[big ? 0.042 : 0.03, big ? 0.05 : 0.037, 40]} />
        <meshBasicMaterial color={active ? '#3d7bff' : '#9aa1a9'} transparent
          opacity={big ? 0.9 : 0.42} toneMapped={false} depthWrite={false} depthTest={false} />
      </mesh>
      {big && (
        <Html center position={[0, 0.09, 0]} style={{ pointerEvents: 'none' }}>
          <span className="hotspot" data-active={active}>{label}</span>
        </Html>
      )}
    </group>
  )
}

function Hotspot({ system, bounds, active, onSelect }: {
  system: System; bounds: Bounds; active: boolean; onSelect: () => void
}) {
  const [hover, setHover] = useState(false)
  const [fx, fy, fz] = system.anchor as [number, number, number]
  const pos = useMemo<[number, number, number]>(
    () => [(fx - 0.5) * bounds.w, fy * bounds.h, (fz - 0.5) * bounds.l], [fx, fy, fz, bounds])
  return (
    <group position={pos}>
      <Pin active={active} hover={hover} label={(system as any).short ?? system.name}
        onOver={() => setHover(true)} onOut={() => setHover(false)} onClick={onSelect} />
    </group>
  )
}

function FanChild({ system, bounds, centre, open, active, onSelect }: {
  system: System; bounds: Bounds; centre: THREE.Vector3; open: boolean
  active: boolean; onSelect: () => void
}) {
  const g = useRef<THREE.Group>(null)
  const [hover, setHover] = useState(false)
  const [fx, fy, fz] = system.anchor as [number, number, number]
  const own = useMemo(() => new THREE.Vector3((fx - 0.5) * bounds.w, fy * bounds.h, (fz - 0.5) * bounds.l),
    [fx, fy, fz, bounds])
  const target = useMemo(() => own.clone().sub(centre).add(new THREE.Vector3(...(FAN[system.id] ?? [0, 0, 0]))),
    [own, centre, system.id])

  useFrame((_, dt) => {
    if (!g.current) return
    const goal = open ? target : new THREE.Vector3(0, 0, 0)
    g.current.position.lerp(goal, Math.min(1, dt * 7))
    const s = open ? 1 : 0.001
    g.current.scale.lerp(new THREE.Vector3(s, s, s), Math.min(1, dt * 9))
  })

  return (
    <group ref={g}>
      <Pin active={active} hover={hover || open} label={(system as any).short ?? system.name} size={1}
        onOver={() => setHover(true)} onOut={() => setHover(false)} onClick={onSelect} />
    </group>
  )
}

function EngineBay({ systems, bounds, open, onToggle, active, onSelect }: {
  systems: System[]; bounds: Bounds; open: boolean; onToggle: () => void
  active: string | null; onSelect: (id: string) => void
}) {
  const [hover, setHover] = useState(false)
  const centre = useMemo(() => {
    const v = new THREE.Vector3()
    systems.forEach((s) => {
      const [fx, fy, fz] = s.anchor as [number, number, number]
      v.add(new THREE.Vector3((fx - 0.5) * bounds.w, fy * bounds.h, (fz - 0.5) * bounds.l))
    })
    return v.divideScalar(systems.length)
  }, [systems, bounds])

  return (
    <group position={centre}>
      <Pin active={open} hover={hover} label="Engine bay" onOver={() => setHover(true)}
        onOut={() => setHover(false)} onClick={onToggle} size={open ? 0.85 : 1} />
      {systems.map((s) => (
        <FanChild key={s.id} system={s} bounds={bounds} centre={centre} open={open}
          active={active === s.id} onSelect={() => onSelect(s.id)} />
      ))}
    </group>
  )
}

/* Real geometry under the cursor, so a wing or a brake caliper can answer for itself. */
const PICK: [RegExp, string][] = [
  [/caliper|rotor/i, 'brakes'],
  [/tire|wheel(?!.*steering)/i, 'wheels-tires'],
  [/bumperfa|mirror|skirt|headlight|taillight|trunk/i, 'body-safety'],
  [/hooda/i, 'engine'],
]

function MeshPick({ enabled, onPick }: { enabled: boolean; onPick: (id: string) => void }) {
  const { scene, camera, gl, raycaster } = useThree()
  const held = useRef<THREE.Mesh | null>(null)

  useEffect(() => {
    if (!enabled) return
    const el = gl.domElement
    const point = new THREE.Vector2()

    const restore = () => {
      const m = held.current?.material as THREE.MeshStandardMaterial | undefined
      if (m && m.userData.origEmissive !== undefined) {
        m.emissive.setHex(m.userData.origEmissive as number)
        m.emissiveIntensity = m.userData.origIntensity as number
      }
      held.current = null
      el.style.cursor = 'default'
      delete el.dataset.sys
    }

    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect()
      point.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1)
      raycaster.setFromCamera(point, camera)
      const hits = raycaster.intersectObjects(scene.children, true)
      let mesh: THREE.Mesh | null = null
      let sys: string | null = null
      for (const h of hits) {
        const o = h.object as THREE.Mesh
        const tag = `${o.name} ${(o.material as THREE.Material)?.name ?? ''}`
        const hit = PICK.find(([re]) => re.test(tag))
        if (hit) { mesh = o; sys = hit[1]; break }
      }
      if (held.current && (!mesh || mesh !== held.current)) restore()
      if (mesh && sys) {
        let m = mesh.material as THREE.MeshStandardMaterial
        if (!m.userData.cloned) {
          m = m.clone()
          m.userData.cloned = true
          m.userData.origEmissive = (mesh.material as THREE.MeshStandardMaterial).emissive.getHex()
          m.userData.origIntensity = (mesh.material as THREE.MeshStandardMaterial).emissiveIntensity
          mesh.material = m
        }
        m.emissive = new THREE.Color('#1d4ed8')
        m.emissiveIntensity = 0.85
        held.current = mesh
        el.style.cursor = 'pointer'
        el.dataset.sys = sys
      }
    }

    const down = () => { if (el.dataset.sys) onPick(el.dataset.sys) }
    const leave = () => restore()

    el.addEventListener('pointermove', move)
    el.addEventListener('pointerdown', down)
    el.addEventListener('pointerleave', leave)
    return () => {
      el.removeEventListener('pointermove', move)
      el.removeEventListener('pointerdown', down)
      el.removeEventListener('pointerleave', leave)
      restore()
    }
  }, [enabled, scene, camera, gl, raycaster, onPick])

  return null
}

function Rig({ target, mode, bounds, wheel }: {
  target: THREE.Vector3 | null; mode: 'showroom' | 'cockpit'; bounds: Bounds | null
  wheel: { fx: number; fy: number; fz: number } | null
}) {
  const controls = useRef<any>(null)
  const { camera } = useThree()
  const home = useRef(new THREE.Vector3(4.9, 1.55, 5.6))
  const was = useRef(mode)

  useEffect(() => {
    const cam = camera as THREE.PerspectiveCamera
    cam.fov = mode === 'cockpit' ? 58 : 32
    cam.updateProjectionMatrix()
  }, [camera, mode])

  const seat = useMemo(() => {
    if (!bounds || !wheel) return null
    const at = new THREE.Vector3((wheel.fx - 0.5) * bounds.w, wheel.fy * bounds.h + LIFT, (wheel.fz - 0.5) * bounds.l)
    const eye = at.clone().add(new THREE.Vector3(0, 0.24, -0.70))
    return { aim: at, eye }
  }, [bounds, wheel])
  const eye = seat?.eye ?? null
  const dash = seat?.aim ?? null

  useFrame((_, dt) => {
    if (!controls.current) return
    const steps = Math.min(1, dt * 3)
    if (mode === 'cockpit' && eye && dash) {
      camera.position.lerp(eye, Math.min(1, dt * 4))
      controls.current.target.lerp(dash, Math.min(1, dt * 4))
    } else {
      if (was.current === 'cockpit') camera.position.lerp(home.current, steps)
      controls.current.target.lerp(target ?? new THREE.Vector3(0, 0.55, 0), steps)
    }
    was.current = mode
    controls.current.update()
  })

  return (
    <OrbitControls ref={controls} makeDefault enablePan={mode === 'cockpit'}
      enableDamping dampingFactor={0.075}
      minDistance={mode === 'cockpit' ? 0.55 : 4.2}
      maxDistance={mode === 'cockpit' ? 2.2 : 11}
      minPolarAngle={mode === 'cockpit' ? 0.7 : 0.22}
      maxPolarAngle={mode === 'cockpit' ? 2.2 : Math.PI / 2.06}
      autoRotate={mode === 'showroom' && !target} autoRotateSpeed={0.32} />
  )
}

export default function Showroom({ active, onSelect, panelOffset, mode, hood, trunk }: {
  active: string | null; onSelect: (id: string | null) => void; panelOffset: boolean
  mode: 'showroom' | 'cockpit'; hood: boolean; trunk: boolean
}) {
  const [bounds, setBounds] = useState<Bounds | null>(null)
  const [parts, setParts] = useState<Parts>({ hood: null, trunk: null, wheel: null })
  const [bayOpen, setBayOpen] = useState(
    typeof location !== 'undefined' && new URLSearchParams(location.search).get('cluster') === CLUSTER_ID)

  const clustered = useMemo(() => kb.systems.filter((s) => s.cluster === CLUSTER_ID), [])
  const loose = useMemo(() => kb.systems.filter((s) => s.cluster !== CLUSTER_ID), [])
  const onParts = useRef((p: Parts) => setParts(p)).current

  const target = useMemo(() => {
    const s = kb.systems.find((x) => x.id === active)
    if (!s || !bounds) return null
    const [fx, fy, fz] = s.anchor as [number, number, number]
    return new THREE.Vector3((fx - 0.5) * bounds.w, fy * bounds.h, (fz - 0.5) * bounds.l)
  }, [active, bounds])

  return (
    <>
      {!bounds && <div className="loading">Loading the car</div>}
      <Canvas shadows dpr={[1, 2]} camera={{ position: [4.9, 1.55, 5.6], fov: 32 }}
        gl={{ antialias: true, alpha: true }} style={{ touchAction: 'none' }}>
        <Suspense fallback={null}>
          <group position={[panelOffset ? -0.5 : 0, 0, 0]}>
            <Car onBounds={setBounds} onParts={onParts} mode={mode} />
            <Lids parts={parts} hood={hood} trunk={trunk} />
            {bounds && mode === 'showroom' && loose.map((s) => (
              <Hotspot key={s.id} system={s} bounds={bounds} active={active === s.id}
                onSelect={() => onSelect(active === s.id ? null : s.id)} />
            ))}
            {bounds && mode === 'showroom' && (
              <EngineBay systems={clustered} bounds={bounds} open={bayOpen}
                onToggle={() => setBayOpen((v) => !v)} active={active}
                onSelect={(id) => onSelect(id)} />
            )}
          </group>
          <mesh rotation={[-Math.PI / 2, 0, 0]}>
            <planeGeometry args={[70, 70]} />
            <MeshReflectorMaterial resolution={1024} blur={[380, 110]} mixBlur={0.9} mixStrength={30}
              roughness={0.8} depthScale={1.1} minDepthThreshold={0.4} maxDepthThreshold={1.3}
              color="#14181d" metalness={0.6} mirror={0.45} />
          </mesh>
          <ContactShadows position={[0, 0.002, 0]} opacity={0.5} scale={13} blur={3.2} far={3.6} color="#000000" />
          <MeshPick enabled={mode === 'showroom'} onPick={(id) => onSelect(id)} />
        </Suspense>

        <ambientLight intensity={0.55} />
        <directionalLight position={[4, 7, 5]} intensity={2.1} color="#ffffff" castShadow
          shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} />
        <spotLight position={[-6, 8, -4]} angle={0.62} penumbra={1} intensity={90} color="#dfe9ff" />
        <spotLight position={[6, 6.5, 5]} angle={0.7} penumbra={1} intensity={60} color="#ffffff" />
        <spotLight position={[0, 9, -8]} angle={0.55} penumbra={1} intensity={45} color="#9fc0ff" />
        <pointLight position={[0, 0.4, 6]} intensity={12} color="#ffffff" />
        {mode === 'cockpit' && (
          <>
            <pointLight position={[0, 1.15, 0.1]} intensity={5} distance={3.2} color="#fff2e0" />
            <pointLight position={[0, 0.85, 0.9]} intensity={2.2} distance={2.4} color="#cfe0ff" />
            <ambientLight intensity={0.35} />
          </>
        )}
        <Rig target={target} mode={mode} bounds={bounds} wheel={parts.wheel} />
      </Canvas>
    </>
  )
}
