import { Suspense, useEffect, useMemo } from "react";
import { Canvas, useLoader, useThree, type ThreeEvent } from "@react-three/fiber";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { REFERENCE_MODEL } from "./referenceModel";

type ModelAsset = {
  id: string;
  asset_tag: string;
  name: string;
  model_position?: [number, number, number];
};

type Props = {
  assets?: ModelAsset[];
  modelUrl?: string;
  referenceModel?: boolean;
  onSelect?: (asset: ModelAsset) => void;
};

function CameraControls({ hasModel }: { hasModel: boolean }) {
  const { camera, gl } = useThree();
  useEffect(() => {
    const controls = new OrbitControls(camera, gl.domElement);
    controls.enableDamping = true;
    if (hasModel) camera.position.set(18, 15, 20);
    else camera.position.set(9, 8, 11);
    camera.updateProjectionMatrix();
    controls.target.set(0, hasModel ? 7 : 0.4, 0);
    controls.update();
    return () => controls.dispose();
  }, [camera, gl, hasModel]);
  return null;
}

function ImportedModel({ url }: { url: string }) {
  const gltf = useLoader(GLTFLoader, url);
  const scene = useMemo(() => gltf.scene.clone(true), [gltf.scene]);
  return <primitive object={scene} />;
}

function AssetMarker({ asset, onSelect }: { asset: ModelAsset; onSelect?: Props["onSelect"] }) {
  const [x, y, z] = asset.model_position ?? [0, 0, 0];
  return (
    <group position={[x, y, z]} onClick={(event: ThreeEvent<MouseEvent>) => { event.stopPropagation(); onSelect?.(asset); }}>
      <mesh position={[0, 0.22, 0]}><cylinderGeometry args={[0.045, 0.045, 0.44, 12]} /><meshStandardMaterial color="#d98938" /></mesh>
      <mesh position={[0, 0.49, 0]}><sphereGeometry args={[0.12, 16, 16]} /><meshStandardMaterial color="#e65d50" emissive="#6b1712" /></mesh>
    </group>
  );
}

function Scene({ assets, modelUrl, onSelect }: Props) {
  const locatedAssets = (assets ?? []).filter((asset) => asset.model_position);

  return (
    <>
      <CameraControls hasModel={Boolean(modelUrl)} />
      <ambientLight intensity={1.5} />
      <directionalLight position={[6, 9, 5]} intensity={1.8} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.12, 0]}>
        <planeGeometry args={modelUrl ? [24, 24] : [12, 12]} />
        <meshStandardMaterial color="#e8eef3" />
      </mesh>
      {modelUrl ? (
        <Suspense fallback={null}><ImportedModel url={modelUrl} /></Suspense>
      ) : (
        <>
          <mesh position={[0, 0.08, 0]}>
            <boxGeometry args={[6, 0.35, 4]} />
            <meshStandardMaterial color="#8497a7" />
          </mesh>
          <mesh position={[-2.2, 0.55, -1.5]}>
            <boxGeometry args={[1.1, 0.6, 1]} />
            <meshStandardMaterial color="#2878c7" />
          </mesh>
          <mesh position={[2.3, 0.42, 1.2]}>
            <cylinderGeometry args={[0.52, 0.52, 0.7, 24]} />
            <meshStandardMaterial color="#708395" />
          </mesh>
        </>
      )}
      {locatedAssets.map((asset) => <AssetMarker key={asset.id} asset={asset} onSelect={onSelect} />)}
    </>
  );
}

export default function ModelPreview({ assets = [], modelUrl, referenceModel = false, onSelect }: Props) {
  if (referenceModel) {
    return (
      <iframe
        className="external-model-frame"
        title={`${REFERENCE_MODEL.title} 3D reference`}
        src={REFERENCE_MODEL.embedUrl}
        allow="autoplay; fullscreen; xr-spatial-tracking"
        allowFullScreen
        loading="lazy"
      />
    );
  }

  return (
    <Canvas
      camera={modelUrl ? { position: [18, 15, 20], fov: 42 } : { position: [9, 8, 11], fov: 42 }}
      style={{ touchAction: "none" }}
    >
      <Scene assets={assets} modelUrl={modelUrl} onSelect={onSelect} />
    </Canvas>
  );
}
