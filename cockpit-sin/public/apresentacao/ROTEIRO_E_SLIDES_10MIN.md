# Roteiro de Apresentação Didática (10 Minutos · 6 Slides)
## Entendendo a Curva do Pato nos Meios Energéticos & Arquitetura do Cockpit-SIN

> **Disciplina:** Meios Energéticos  
> **Grupo:** Luiz, Mateus e Marcos  
> **Tempo Total Limite:** 10 minutos (8m30s–9m00s de apresentação + margem para perguntas)  
> **Arquivo Interativo:** `Documentos/apresentacao/index.html` (modo claro vibrante, animação em loop na capa e sequenciador de ~6s por etapa nos slides 2 a 6).

---

## 1. Guia Geral de Ritmo (6 Slides · 10 Minutos)

| Slide | Tema Principal | Minutagem | Duração | Destaque Visual |
|---|---|---|---|---|
| **Slide 1** | Capa: A Curva do Pato nos Meios Energéticos | `00:00 - 01:00` | 1m 00s | Animação em loop 24h + Grupo (Luiz, Mateus e Marcos) |
| **Slide 2** | O que é a Curva do Pato? (Passo a Passo) | `01:00 - 03:00` | 2m 00s | Animação sequencial (6s/etapa) + Contexto |
| **Slide 3** | Meios Energéticos: Energia (MWh) vs. Potência (MW) | `03:00 - 05:00` | 2m 00s | Diagrama Solar/Eólica vs. Hidro/BESS vs. Térmicas/SIN |
| **Slide 4** | Por que Prever a Rampa Importa na Operação? | `05:00 - 06:45` | 1m 45s | Faixas seguras (P10–P90), Curtailment e Baterias BESS |
| **Slide 5** | Arquitetura da Solução (3 Camadas + Hermes) | `06:45 - 08:30` | 1m 45s | Dados ONS/Clima → Orquestrador Hermes → Cockpit-SIN |
| **Slide 6** | Síntese: Lições para Meios Energéticos | `08:30 - 10:00` | 1m 30s | Telas reais do Cockpit-SIN + fechamento |

---

## 2. Roteiro de Fala Slide a Slide

### SLIDE 1 (`00:00 – 01:00`) — Capa & Abertura
* **Fala sugerida:**
  > *"Bom dia a todos! Nosso grupo é formado por Luiz, Mateus e Marcos, e hoje vamos apresentar um tema central da disciplina de Meios Energéticos: a Curva do Pato no Sistema Interligado Nacional.*
  >
  > *Enquanto vocês observam a animação em loop funcionando na tela — com geração solar, eólica, hidrelétrica e baterias atendendo o consumo ao longo das 24 horas —, nosso objetivo é explicar de forma simples por que o entardecer se tornou o momento mais desafiador da nossa matriz e mostrar a arquitetura do sistema que construímos para prever e apoiar essa operação."*

---

### SLIDE 2 (`01:00 – 03:00`) — O que é a Curva do Pato?
* **Ritmo:** A cada ~6 segundos o gráfico desenha a curva e destaca o card de contexto correspondente.
* **Fala sugerida:**
  > *"Vamos entender a Curva do Pato passo a passo:*
  >
  > *1. Primeiro entra a linha azul (Demanda Total): é o consumo de casas, comércios e indústrias nas 24h, com pico no começo da noite.*
  > *2. Entre 10h e 15h, entra forte a energia solar. Ela atende boa parte do consumo e derruba a carga líquida que sobra para as outras usinas — formando a 'barriga do pato'. Quando gera mais que o consumo, o operador precisa cortar energia limpa (curtailment).*
  > *3. Entre 17h e 19h ocorre o choque: o sol cai a zero bem na hora em que as famílias chegam em casa e ligam chuveiro, luzes e ar-condicionado. Essa subida íngreme é o 'pescoço do pato'.*
  > *4. Em resumo: Carga Líquida = Demanda Total − Solar (− Eólica)."*

---

### SLIDE 3 (`03:00 – 05:00`) — Meios Energéticos: Energia vs. Potência
* **Fala sugerida:**
  > *"Conectando direto com Meios Energéticos: por que a Curva do Pato dá tanto trabalho se temos bastante energia?*
  >
  > *1. Solar e eólica entregam muita ENERGIA (MWh) barata e limpa, mas dependem do clima e não têm inércia física relevante para segurar oscilações instantâneas.*
  > *2. Quem segura a rampa das 18h são os meios flexíveis — hidrelétricas com reservatório e baterias (BESS). Eles entregam POTÊNCIA rápida (MW) e mantêm a frequência da rede em 60 Hz.*
  > *3. O SIN interliga as quatro regiões do país para diluir nuvens e ventos locais. Quando falta água ou transmissão na rampa, entram as termelétricas como retaguarda firme, porém mais caras. Energia é volume no dia; potência é velocidade na hora certa!"*

---

### SLIDE 4 (`05:00 – 06:45`) — Por que Prever a Rampa Importa?
* **Fala sugerida:**
  > *"Como o operador se prepara para essa rampa?*
  >
  > *1. Prever apenas um número médio esconde o risco: uma nuvem densa ou queda de vento pode derrubar a geração na hora crítica.*
  > *2. O custo do erro é assimétrico: errar para menos coloca a rede em risco e aciona térmicas caras; errar para mais desperdiça energia limpa (curtailment).*
  > *3. Trabalhando com faixas seguras (mínimo, provável e máximo) e baterias (BESS), carregamos na barriga solar das 12h e descarregamos no pescoço do pato às 18h — reduzindo 49,8% do custo de reserva no protótipo."*

---

### SLIDE 5 (`06:45 – 08:30`) — Arquitetura da Solução
* **Fala sugerida:**
  > *"Entrando na arquitetura do sistema que desenvolvemos, dividimos a solução em três camadas simples e modulares:*
  >
  > *1. Camada de Dados Reais: agentes automáticos coletam séries horárias abertas do ONS e dados climáticos, armazenando tudo em banco SQLite local sem dados fictícios (Zero-Mock).*
  > *2. Núcleo Inteligente (Orquestrador Hermes): coordena agentes especialistas independentes — preparo de dados, previsão por faixas, detector de rampas críticas e otimizador de baterias.*
  > *3. Camada de Operação (Cockpit-SIN): uma API FastAPI alimenta o painel web em React com o mapa do sistema e um assistente conversacional para o operador."*

---

### SLIDE 6 (`08:30 – 10:00`) — Síntese & Lições para Meios Energéticos
* **Fala sugerida:**
  > *"Para fechar em três aprendizados para Meios Energéticos:*
  >
  > *1. O gargalo da transição energética mudou de volume total de energia para flexibilidade e potência na rampa.*
  > *2. Nenhum meio energético funciona sozinho: solar e eólica precisam de hidrelétricas, baterias, transmissão robusta e coordenação.*
  > *3. Arquiteturas modulares com dados reais — como o Cockpit-SIN ao lado — transformam um desafio físico complexo em operação clara, limpa e segura.*
  >
  > *Em nome de Luiz, Mateus e Marcos, agradecemos e abrimos para perguntas!"*

---

## 3. Atalhos do Deck Interativo
* `←` / `→` ou `Espaço`: Voltar / avançar slide.
* `S`: Avançar manualmente para a próxima etapa dentro do slide atual.
* `N`: Abrir/fechar o Roteiro de Fala na lateral.
* `O`: Abrir/fechar a Grade com os 6 slides.
* `T` / `R`: Iniciar/pausar ou reiniciar o cronômetro de `10:00`.
* `F`: Tela cheia.
