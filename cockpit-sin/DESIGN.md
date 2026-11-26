---
name: cockpit-ons-sin
name_en: Cockpit ONS-SIN
description: |
  Design contract para o Cockpit do Sistema Interligado Nacional (SIN).
  Baseado na paleta ONS, tokens locais (src/design-system/tokens.ts) e
  restrições absolutas para evitar "AI slop" (clichês visuais/copia).
platform: desktop/web
scenario: operational_dashboard
preview_type: sandboxed_iframe
fidelity: production
---

# DESIGN.md — Cockpit ONS-SIN

## 1. Marca / Contrato Visual
- **Fundo primário:** `#0A0E17` (neutro 90% da UI)
- **Fundo secundário:** `#111827` (header, sidebar, cards)
- **Card:** `#1E293B`
- **Bordas sutis:** `#374151` | **Foco:** `#4B5563`
- **Tipo UI:** Inter / system-ui. **Mono:** JetBrains Mono / Fira Code.
- **Nenhum emoji. Nenhum Lorem Ipsum. Nenhum texto genérico ("John Doe", "Acme Corp").**

## 2. Paleta — Uso Restrito (não misturar)

### 2.1 Semânticas — APENAS alertas, rampas, falhas
| Token | Hex | Uso |
|---|---|---|
| `semantic.critical` | `#EF4444` | Rampa DOWN crítica, ERAC, blackout |
| `semantic.warning` | `#F59E0B` | Rampa UP warning, curtailment, latência |
| `semantic.nominal` | `#10B981` | Operação normal, reserva OK |
| `semantic.info` | `#3B82F6` | Pipeline, Hermes OK, frequência |

### 2.2 Subsistemas — APENAS legendas, gráficos, ícones de mapa (NUNCA botões/nav)
| Token | Hex | Região |
|---|---|---|
| `subsystem.se_co` | `#3B82F6` | Sudeste / Centro-Oeste |
| `subsystem.ne` | `#EAB308` | Nordeste |
| `subsystem.s` | `#059669` | Sul |
| `subsystem.n` | `#06B6D4` | Norte |

### 2.3 Neutros (90% da UI)
- `bgPrimary`: `#0A0E17`
- `bgSecondary`: `#111827`
- `bgCard`: `#1E293B`
- `bgHover`: `#1F2937`
- `border`: `#374151`
- `borderStrong`: `#4B5563`
- `textPrimary`: `#F9FAFB`
- `textSecondary`: `#9CA3AF`
- `textMuted`: `#6B7280`

## 3. Tipografia
- **UI:** Inter, system-ui (`fontFamilies.ui`)
- **Mono:** JetBrains Mono / Fira Code / Consolas (`fontFamilies.mono`)
- **Tamanhos (rem):** xs(0.625) / sm(0.75) / base(0.875) / lg(1) / xl(1.125) / 2xl(1.5) / 3xl(2)
- **Pesos:** normal(400) / medium(500) / semibold(600) / bold(700)
- **Line-height:** tight(1.1) / normal(1.5) / relaxed(1.75)
- **Uppercase labels:** `letter-spacing: wider (0.1em)`

## 4. Layout / Dimensões (fixas no código)
- Header: `48px`
- KPI bar: `56px`
- Sidebar (collapsed): `56px` / (expanded): `240px`
- Slide-in: `320px`
- Chart min-height: `400px`
- Breakpoints: sm(640) / md(768) / lg(1024) / xl(1280) / 2xl(1536)

## 5. Componentes Principais (referência direta ao código)
| Componente | Arquivo / Seção | Regra |
|---|---|---|
| `Header` | `components/Header` | 4 view modes. Fundo `bgSecondary`. Nenhum gradiente. |
| `Sidebar` | `components/Sidebar` | Subsystems / Horizontes / Ativos. Ícones de mapa só com cores `subsystem`. |
| `KPIStrip` | `components/KPIStrip` | 4 cards. Valores `textPrimary` (`2xl`), labels `textSecondary` (`sm`). |
| `MainContent` | `components/MainContent` | Placeholders renderizados. Nenhum `rounded-full` em containers grandes. |
| `AlertPanel` | `components/AlertPanel` | OpSDA. Usa `semantic.critical` / `warning` / `nominal` / `info` conforme severidade. |
| `ActionPanel` | `components/ActionPanel` | BESS / Hidro. Estado `interactive.focus` (`#3B82F6`) apenas em foco ativo. |

## 6. Sombras — SOMENTE estas (não inventar)
- `sm`: `0 1px 2px rgba(0,0,0,0.3)`
- `md`: `0 4px 6px -1px rgba(0,0,0,0.4), 0 2px 4px -2px rgba(0,0,0,0.3)`
- `focus`: `0 0 0 2px rgba(59,130,246,0.4)`
- `slideIn`: `0 -4px 20px -4px rgba(0,0,0,0.5), 0 0 0 1px rgba(55,65,81,0.5)`
- **Nenhuma sombra `shadow-xl`, `shadow-2xl`, `shadow-inner` genérica. Nenhum `drop-shadow` colorido.**

## 7. Restrições Absolutas (Anti-AI-Slop)
1. **Cores semânticas (`critical`, `warning`, `nominal`, `info`) só aparecem em alertas, badges de rampa e estados de falha.** Nunca em botões primários, backgrounds de cards ou headers.
2. **Cores de subsistema (`se_co`, `ne`, `s`, `n`) só aparecem em legendas de gráficos, mapas e ícones de localização.** Nunca em botões de navegação ou fundos de painel.
3. **Nenhum gradiente. Nenhuma cor neon. Nenhum `rounded-full` (pill) em containers grandes, cards ou botões primários.**
4. **Nenhuma fonte padrão além de Inter (UI) e JetBrains Mono (mono).** Nenhum `Roboto`, `Open Sans`.
5. **Nenhum emoji. Nenhum `Lorem Ipsum`. Nenhum conteúdo de placeholder genérico.**
6. **Nenhum texto de cópia com clichês de AI:** "Elevate", "Seamless", "Unleash", "Next-Gen", "Game-changer", "Delve". Escrever linguagem direta e específica.
7. **Nenhuma animação pesada.** Durações: `fast=80ms`, `normal=150ms`, `slow=300ms`. Easing: `standard` / `accelerate` / `decelerate` / `spring` (apenas `spring` para bounce sutil, sem exagero).
8. **Nenhuma borda além de `1px solid #374151` para divisores sutis, `#4B5563` para foco ativo.**

## 8. Referências do Código (fonte única da verdade)
- Tokens: `src/design-system/tokens.ts`
- Index CSS: `src/index.css` (`@theme` Tailwind)
- Design system index: `src/design-system/index.ts`
- Componentes: `src/components/*`

## 9. Export / Handoff
- Qualquer protótipo ou refatoração que altere cores, fontes, sombras ou layout deve respeitar este arquivo.
- Se uma alteração quebra uma restrição absoluta, rejeitar (não mesclar) até corrigir.
- Design system não é copiado no CWD; é lido como contexto pelo agente via `DESIGN.md` + `tokens.ts`.
