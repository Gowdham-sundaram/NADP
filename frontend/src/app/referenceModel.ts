export const REFERENCE_MODEL = {
  title: "Oil Platform Troll A",
  author: "Arkikon",
  authorUrl: "https://sketchfab.com/ragnar",
  modelUrl: "https://sketchfab.com/3d-models/oil-platform-troll-a-6b0c42c58598434986d59073ff360429",
  embedUrl: "https://sketchfab.com/models/6b0c42c58598434986d59073ff360429/embed?autostart=1&preload=1&ui_infos=1&ui_watermark=1",
  licenseLabel: "CC BY 4.0",
  licenseUrl: "https://creativecommons.org/licenses/by/4.0/",
} as const;

export function isDefaultDemoModel(fileName: string | null | undefined, modelName?: string | null) {
  return fileName === "naoo_demo_platform.glb"
    || fileName === "synthetic-nadp-01-original.glb"
    || modelName === "NAOO Synthetic Platform";
}
