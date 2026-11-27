# PREVENDO A CURVA DO PATO NO BRASIL: COMO EQUILIBRAR SOLAR, VENTO E BATERIAS
## Uma abordagem integrada e acessível sobre a transição elétrica no Brasil e o sistema Cockpit ONS-SIN

**Autor:** Luiz Antonio Goes Junior — **RA:** 183019 | Curso: Engenharia Civil (Aluno Especial)  
**Instituição:** Universidade Estadual de Campinas (UNICAMP) — Faculdade de Engenharia Civil, Arquitetura e Urbanismo (FECFAU), Departamento de Recursos Hídricos, Energéticos e Ambientais, Campinas (SP), Brasil, 2026  
**Disciplina:** Meios Energéticos  
**Docentes Responsáveis:**  
- **Prof. Dr. Alberto Luiz Francato:** Professor Titular (MS-6) da FECFAU/UNICAMP (Diretor da unidade na gestão 2018–2022); Engenheiro Civil pela EESC-USP (1994), Mestre (1997) e Doutor (2002) em Engenharia Civil (Recursos Hídricos) pela UNICAMP, e Livre-Docente em Planejamento Energético e Sistemas Elétricos pela UNICAMP (2014).  
- **Prof. Dr. Vinícius de Carvalho Neiva Pinheiro:** Professor Doutor (MS-3.1) do Departamento de Recursos Hídricos da FECFAU/UNICAMP; Engenheiro Civil pela UNICAMP, Mestre (2016) e Doutor (2020) em Engenharia Civil — Recursos Hídricos, Energéticos e Ambientais (Planejamento Energético) pela UNICAMP, com período de Doutorado Sanduíche na Universidade de Princeton (EUA).

---

## RESUMO

Este texto apresenta, em linguagem simples e direta, o principal desafio atual da operação elétrica brasileira: a **Curva do Pato**. Ao meio-dia, painéis solares geram energia limpa em abundância; ao pôr do sol, essa geração zera justamente quando o consumo residencial dispara. Usando dados públicos do ONS (2023–2026), o **Cockpit ONS-SIN** une previsão com margem de segurança, baterias (BESS) e módulos automatizados para antecipar mudanças bruscas sem desperdício.

**Palavras-chave:** Curva do Pato; Meios Energéticos; energia solar e eólica; baterias; Sistema Interligado Nacional.

## 1. A CURVA DO PATO

A eletricidade segue uma regra simples e exigente: **toda energia usada nas casas e indústrias precisa ser gerada exatamente no mesmo segundo**. Ao contrário de água em um reservatório, energia elétrica não fica parada dentro dos fios. Para manter a rede estável em **60 Hz**, produção e consumo precisam caminhar juntos o tempo todo.

Antigamente, grandes hidrelétricas ajustavam esse equilíbrio abrindo ou fechando comportas conforme a demanda. Hoje, com muita energia solar nas cidades e parques solares no país, a rotina diária da rede mudou e ganhou o desenho conhecido como **Curva do Pato** (Figura 1):

- **Meio-dia ("barriga do pato"):** o sol forte gera bastante eletricidade limpa. Sobra pouca necessidade de acionar outras usinas e, às vezes, parte dessa energia acaba cortada (*curtailment*).
- **Fim da tarde ("pescoço do pato"):** entre 17h e 19h, o sol desaparece justo quando as famílias ligam luzes, chuveiros e ar-condicionado. Em apenas duas horas, o restante do sistema precisa subir mais de **4.200 MW** no Nordeste para cobrir o vazio solar.

![Figura 1 — O Fenômeno da Curva do Pato no SIN](/images/article/figura1_curva_do_pato.png)

<p class="figure-caption"><strong>Figura 1</strong> — Perfil diário no SIN: ao entardecer, a queda solar soma-se ao pico de consumo e forma o "pescoço do pato". <em>Fonte: Elaborado pelo autor (2026), com dados do ONS.</em></p>

## 2. ENERGIA VS. POTÊNCIA

Na disciplina de **Meios Energéticos**, duas medidas explicam por que essa troca rápida no fim da tarde importa tanto:

- **Energia (MWh):** é o *volume total* produzido ao longo das horas — comparável ao tamanho de uma caixa d'água.
- **Potência (MW):** é a *rapidez instantânea* de entrega — comparável à largura do cano na hora do aperto.

Solar e eólica entregam bastante energia limpa, mas dependem do clima. Por isso, o **Sistema Interligado Nacional (SIN)** combina fontes complementares (Tabela 1) e conecta **quatro grandes regiões** (Norte, Nordeste, Sudeste/Centro-Oeste e Sul) por linhas de alta tensão para equilibrar oferta e consumo em tempo real a **60,00 Hz**.

**Tabela 1** — Comparação simples dos principais meios energéticos no Brasil.

| Meio Energético | Função principal | Vantagem | Limitação |
|---|---|---|---|
| **Hidrelétrica** | Equilíbrio e reserva rápida | Responde em minutos | Depende das chuvas |
| **Solar** | Geração diurna barata | Limpa e previsível pelo sol | Zera ao anoitecer |
| **Eólica** | Produção forte no Nordeste | Baixo custo e renovável | Varia com frentes e ventos |
| **Baterias (BESS)** | Estoque de curto prazo | Entrega rápida às 18h | Custo maior no pico |
| **Termelétrica** | Retaguarda de segurança | Não depende do clima | Combustível caro e emissões |

*Fonte: Elaborado pelo autor (2026), com base nos Procedimentos de Rede do ONS [4].*

## 3. PREVISÃO E BATERIAS

Apostar em **um único número fixo** para a hora seguinte é arriscado: se o vento mudar ou uma nuvem cobrir o sol antes do esperado, pode faltar reserva de potência. Por isso, o sistema calcula **um cenário central esperado (P50)** junto com **uma faixa de segurança (P10 a P90)** — parecida com a margem de erro de uma previsão do tempo.

Em dias calmos, a faixa fica estreita; com clima instável, ela se alarga para alertar o operador. Testado com dados do ONS (2023–2026), o modelo reduziu em **52,8%** o erro horário na eólica do Nordeste e manteve cobertura acima de **80%** nas **16 séries avaliadas** (4 fontes × 4 regiões) [1, 2, 3].

Para suavizar a subida do entardecer, a plataforma simula também **baterias (BESS)** integradas às hidrelétricas, em linha com estudos de despacho ótimo com armazenamento para fontes intermitentes no Brasil desenvolvidos na própria UNICAMP [5] (Figura 2): carrega-se o sistema com a sobra solar do meio-dia e descarrega-se às 18h, reduzindo custos de reserva em **49,8%** no cenário nordestino simulado.

![Figura 2 — Otimização com Baterias (BESS) e Hidrelétricas](/images/article/figura15_print_despacho_bess.png)

<p class="figure-caption"><strong>Figura 2</strong> — Painel de simulação no Cockpit ONS-SIN: uso coordenado de baterias e água reduz em 49,8% o custo operacional frente ao cenário base. <em>Fonte: Elaborado pelo autor (2026).</em></p>

## 4. O SISTEMA COCKPIT-SIN

Para facilitar o uso prático, o **Cockpit ONS-SIN** e o coordenador **Hermes Orchestrator** dividem o trabalho em pequenos módulos digitais ("agentes"), ilustrados na Figura 3:

1. **Coleta de Dados:** lê automaticamente registros públicos do ONS [3].
2. **Clima:** acompanha previsões de vento, temperatura e radiação solar.
3. **Previsão (16 modelos):** estima o valor esperado (**P50**) por fonte e região.
4. **Margem de Segurança:** ajusta a largura da faixa (**P10–P90**) conforme o risco.
5. **Alertas:** sinaliza antecipadamente subidas ou quedas bruscas de potência.

Quando usado sem servidor local, o sistema ativa **Dados Simulados** para exploração interativa no navegador.

![Figura 3 — Arquitetura Modular do Cockpit ONS-SIN](/images/article/figura14_arquitetura_multi_agente.png)

<p class="figure-caption"><strong>Figura 3</strong> — Arquitetura modular (Figura 14 na Versão Estendida) integrando dados, clima, previsão e alertas. <em>Fonte: Elaborado pelo autor (2026).</em></p>

## 5. CONCLUSÃO

O desafio elétrico do Brasil deixou de ser apenas gerar energia limpa: agora é coordenar **potência rápida** para atravessar o entardecer da Curva do Pato com segurança. Unindo previsão com margem de risco, baterias e visualização clara, o **Cockpit ONS-SIN** aproxima dados públicos e operação inteligente de forma acessível. Para equações matemáticas completas e validação estatística detalhada, acesse a **Versão Estendida** no topo da página.

## REFERÊNCIAS

[1] CUI, M. et al. Characterizing and Analyzing Ramping Events in Wind Power, Solar Power, Load, and Netload. *Renewable Energy*, v. 111, p. 227–244, 2017.

[2] KE, G. et al. LightGBM: A Highly Efficient Gradient Boosting Decision Tree. *NeurIPS*, v. 30, p. 3146–3154, 2017.

[3] ONS. *Dados Abertos de Geração Horária por Usina*. Disponível em: https://dadosabertos.ons.org.br/. Acesso em: out. 2026.

[4] ONS. *Procedimentos de Rede — Módulo 5: Reserva de Regulação*. Versão 2024. Brasília: ONS.

[5] PINHEIRO, V. C. N. *Despacho Ótimo de Sistemas Elétricos com Armazenamento de Energia para Fontes Intermitentes de Geração no Brasil*. 2020. Tese (Doutorado em Engenharia Civil — Recursos Hídricos, Energéticos e Ambientais) — Faculdade de Engenharia Civil, Arquitetura e Urbanismo, Universidade Estadual de Campinas (UNICAMP), Campinas, 2020.
