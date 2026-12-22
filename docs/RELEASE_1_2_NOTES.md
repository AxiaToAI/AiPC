<p align="center">
  <img src="https://raw.githubusercontent.com/AxiaToAI/AiPC/a3273bed386096980c952d744df0edbe0887a974/assets/readme-1.2/hero.webp" alt="AiPC 1.2" width="100%">
</p>

# AiPC 1.2 — Performance & Studio

**Give your agent a real PC.** This release brings a new desktop operator workspace, a substantially expanded MCP tool catalog, adaptive model and client profiles, faster local operations, and native multi-architecture builds.

## Downloads

| Platform | Architecture | Recommended file |
| --- | --- | --- |
| Windows 10/11 | x64 | `AiPC_Win_1.2.0_Desktop.zip` (Studio + Core), or `AiPC_Win_1.2.0.exe` (CLI) |
| Windows 11 | ARM64 | `AiPC_Win_1.2.0_arm64_Desktop.zip` (Studio + Core), or `AiPC_Win_1.2.0_arm64.exe` (CLI) |
| macOS | Apple Silicon (ARM64) | `AiPC_macOS_1.2.0` |
| macOS | Intel (x64) | `AiPC_macOS_1.2.0_x64` |
| Linux | x64 | `AiPC_Linux_1.2.0` |
| Linux | ARM64 | `AiPC_Linux_1.2.0_arm64` |

Windows: extract the **whole Desktop ZIP** and run `AiPC.exe`; keep the adjacent `AiPC-Core.exe`, `core_runtime` and `gui_runtime`. The standalone EXE is the CLI/MCP worker. Windows ARM64 is a native build; the optional WASAPI audio-capture backend is not bundled because its upstream package does not provide ARM64 wheels. Studio on ARM64 requires the appropriate .NET Desktop Runtime and WebView2; its visual behavior is not guaranteed by headless CI.

macOS/Linux: grant OS permissions as needed, and run `chmod +x <binary>` before execution. These are native CLI/MCP builds, not the Windows Studio UI. The Linux x64 and ARM64 artifacts are built on Ubuntu 22.04 and 24.04 respectively; compatibility depends on system libraries and display backends. macOS runners use macOS 15, with separate Intel and Apple Silicon binaries. Windows x64 is built on Windows Server 2022 and ARM64 on Windows 11 ARM64. Builds are unsigned; check the hashes and provenance, and consult the [platform guide](https://github.com/AxiaToAI/AiPC/blob/main/docs/PLATFORM.md).

Each platform build must pass the source suite and frozen MCP handshake, verify its binary architecture, and provide SHA-256 checksums before publishing. See `SHA256SUMS.txt` and platform-specific manifests.

## What's new

<img src="https://raw.githubusercontent.com/AxiaToAI/AiPC/a3273bed386096980c952d744df0edbe0887a974/assets/readme-1.2/tools.webp" width="100%" alt="AiPC MCP tools">

- **151 MCP tools** (up from 70): expanded semantic UI, workspace, developer, diagnostics and catalog capabilities.
- **AiPC Studio:** native rounded Windows interface, light/dark themes, searchable catalog, model/client previews, activity and diagnostics.
- **Adaptive profiles:** 1,719 model IDs (55 documented, 1,664 discovery-only), 63 client records (23 reviewed configuration formats, 9 documented MCP support, 31 discovery-only). Unknown models receive conservative guidance.
- **Localization:** 126 UI variants covering 125 primary language codes; 38 variants have no marked English fallback. The other translations are previews; unverified strings are explicitly marked `[EN]`.
- **Vision and text-first interaction:** native image blocks, semantic snapshots and optional short operator-approved foreground captures. Local sampling rate is not model reasoning FPS.
- **Safety and reliability:** structured input validation, scoped tools, consent, redaction, audit and improved diagnostics.

<img src="https://raw.githubusercontent.com/AxiaToAI/AiPC/a3273bed386096980c952d744df0edbe0887a974/assets/readme-1.2/performance.webp" width="100%" alt="AiPC performance">

## Measured performance vs 1.1.1

| Local operation | 1.1.1 median | 1.2 median | Speedup |
| --- | ---: | ---: | ---: |
| File read | 25.92 ms | 4.70 ms | **5.52×** |
| Directory listing | 31.64 ms | 4.63 ms | **6.83×** |
| File metadata | 25.70 ms | 4.23 ms | **6.08×** |
| File search | 26.23 ms | 4.34 ms | **6.05×** |

Minimal MCP initialization: **17.6% lower latency**; full-profile status median: **56% lower latency**. Estimated metadata tokens: 10,598 full; 1,701 compact; 867 minimal (up to 92% lower for the selected schema profile). Full discovery is larger because there are more tools; this is not a universal model-speed claim. Measurements were conducted on the same Windows hardware/runtime with controlled synthetic local fixtures.

[Benchmark methodology](https://github.com/AxiaToAI/AiPC/blob/main/docs/PERFORMANCE_1_2.md) · [Full tool reference](https://github.com/AxiaToAI/AiPC/blob/main/docs/TOOL_REFERENCE.md) · [Client guide](https://github.com/AxiaToAI/AiPC/blob/main/docs/IDE_COMPATIBILITY_1_2.md)

---

# Русский

**AiPC 1.2 — скорость, новый Studio и адаптивные профили.** Теперь AI-агент может работать с вашим ПК через MCP, используя инструменты в пределах выбранного профиля и разрешений пользователя.

## Что нового

- **151 инструмент MCP** вместо 70: расширены семантический UI, рабочая область, инструменты разработчика, диагностика и каталог.
- **AiPC Studio:** новый интерфейс Windows с закруглениями, светлой и тёмной темами, поиском инструментов, выбором моделей и клиентов.
- **Адаптивные профили:** 1719 идентификаторов моделей, из них 55 имеют документированные профили; 63 клиента и IDE, у 23 проверены форматы конфигурации, 9 документируют MCP. Остальные — каталог обнаружения, не гарантия совместимости.
- **126 языковых вариантов** (125 основных языковых кодов), 38 без отмеченных английских замен. Остальные переводы предварительные, непроверенные строки отмечены `[EN]`.
- **Зрение и семантика:** нативные изображения, текстовые снимки UI и короткое наблюдение выбранного окна после подтверждения. Частота локального захвата не равна частоте работы модели.
- Улучшения валидации, диагностик, контроля разрешений и аудита.

<img src="https://raw.githubusercontent.com/AxiaToAI/AiPC/a3273bed386096980c952d744df0edbe0887a974/assets/readme-1.2/studio.png" width="100%" alt="Реальный скриншот AiPC 1.2 Studio">

## Скорость и ресурсы

На одинаковом ПК и программном окружении: чтение файлов ускорилось в **5,52 раза**, список файлов — в **6,83 раза**, метаданные — в **6,08 раза**, поиск — в **6,05 раза**. Запуск профиля minimal на 17,6% быстрее по измеренной задержке. Compact и minimal сокращают объём схем инструментов примерно на 84% и 92% по сравнению с full. Это не гарантия ускорения самой ИИ-модели.

## Установка

- Windows x64/ARM64: выберите соответствующий Desktop ZIP из таблицы выше, распакуйте весь архив, запустите `AiPC.exe`. Для подключения к IDE используйте `AiPC-Core.exe`. Отдельный EXE — консольная версия.
- ARM64 Windows: нативная сборка, но захват системного звука WASAPI не включён из-за отсутствия ARM64-зависимости; для Studio нужны .NET Desktop Runtime и WebView2.
- macOS Apple Silicon/Intel и Linux x64/ARM64: отдельные нативные CLI/MCP бинарники. Возможности управления рабочим столом зависят от ОС и выданных разрешений.
- Перед запуском проверьте SHA-256. Сборки не подписаны, а CI не заменяет проверку всех аппаратных функций.

[README](https://github.com/AxiaToAI/AiPC#readme) · [Технический отчёт](https://github.com/AxiaToAI/AiPC/blob/main/docs/PERFORMANCE_1_2.md) · [Лицензия MIT](https://github.com/AxiaToAI/AiPC/blob/main/LICENSE)

**AiPC by SYSIK**
