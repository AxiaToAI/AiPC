"use strict";
// Общая карта: npm-пакет -> ассет GitHub-релиза под текущую ОС.
// При bump версии обновить RELEASE_TAG + имена файлов здесь и в package.json.
const RELEASE_TAG = "v1.2.0";

const ASSETS = {
  "win32-x64": "AiPC_Win_1.2.0.exe",
  "win32-arm64": "AiPC_Win_1.2.0_arm64.exe",
  "darwin-x64": "AiPC_macOS_1.2.0_x64",
  "darwin-arm64": "AiPC_macOS_1.2.0",
  "linux-x64": "AiPC_Linux_1.2.0",
  "linux-arm64": "AiPC_Linux_1.2.0_arm64",
};

function assetName() {
  return ASSETS[`${process.platform}-${process.arch}`] || null;
}

function downloadUrl(name) {
  return `https://github.com/AxiaToAI/AiPC/releases/download/${RELEASE_TAG}/${name}`;
}

module.exports = { RELEASE_TAG, ASSETS, assetName, downloadUrl };
