/**
 * Dados pré-compilados do Artigo de Leitura (Versão Inicial)
 * Fonte: ARTIGO_LEITURA.md
 * Gerado automaticamente para a Landing Page PB com sumário lateral
 */

export interface ArticleTocItem {
  id: string;
  title: string;
  level: number;
}

export const READING_ARTICLE_TOC: ArticleTocItem[] = [
  {
    "id": "resumo",
    "title": "RESUMO",
    "level": 2
  },
  {
    "id": "1-a-curva-do-pato",
    "title": "1. A CURVA DO PATO",
    "level": 2
  },
  {
    "id": "2-energia-vs-potência",
    "title": "2. ENERGIA VS. POTÊNCIA",
    "level": 2
  },
  {
    "id": "3-previsão-e-baterias",
    "title": "3. PREVISÃO E BATERIAS",
    "level": 2
  },
  {
    "id": "4-o-sistema-cockpit-sin",
    "title": "4. O SISTEMA COCKPIT-SIN",
    "level": 2
  },
  {
    "id": "5-conclusão",
    "title": "5. CONCLUSÃO",
    "level": 2
  },
  {
    "id": "referências",
    "title": "REFERÊNCIAS",
    "level": 2
  }
];

export const READING_ARTICLE_HTML: string = "<h1><span id=\"topo-artigo\"></span>PREVENDO A CURVA DO PATO NO BRASIL: COMO EQUILIBRAR SOLAR, VENTO E BATERIAS</h1>\n<h2>Uma abordagem integrada e acessível sobre a transição elétrica no Brasil e o sistema Cockpit ONS-SIN</h2>\n<p><strong>Autor:</strong> Luiz Antonio Goes Junior — <strong>RA:</strong> 183019 | Curso: Engenharia Civil (Aluno Especial) · Disciplina: Meios Energéticos · Universidade Estadual de Campinas (UNICAMP), Campinas (SP), Brasil, 2026</p>\n<hr />\n<h2><span id=\"resumo\"></span>RESUMO</h2>\n<p>Este texto apresenta, em linguagem simples e direta, o principal desafio atual da operação elétrica brasileira: a <strong>Curva do Pato</strong>. Ao meio-dia, painéis solares geram energia limpa em abundância; ao pôr do sol, essa geração zera justamente quando o consumo residencial dispara. Usando dados públicos do ONS (2023–2026), o <strong>Cockpit ONS-SIN</strong> une previsão com margem de segurança, baterias (BESS) e módulos automatizados para antecipar mudanças bruscas sem desperdício.</p>\n<p><strong>Palavras-chave:</strong> Curva do Pato; Meios Energéticos; energia solar e eólica; baterias; Sistema Interligado Nacional.</p>\n<h2><span id=\"1-a-curva-do-pato\"></span>1. A CURVA DO PATO</h2>\n<p>A eletricidade segue uma regra simples e exigente: <strong>toda energia usada nas casas e indústrias precisa ser gerada exatamente no mesmo segundo</strong>. Ao contrário de água em um reservatório, energia elétrica não fica parada dentro dos fios. Para manter a rede estável em <strong>60 Hz</strong>, produção e consumo precisam caminhar juntos o tempo todo.</p>\n<p>Antigamente, grandes hidrelétricas ajustavam esse equilíbrio abrindo ou fechando comportas conforme a demanda. Hoje, com muita energia solar nas cidades e parques solares no país, a rotina diária da rede mudou e ganhou o desenho conhecido como <strong>Curva do Pato</strong> (Figura 1):</p>\n<ul>\n<li><strong>Meio-dia (&quot;barriga do pato&quot;):</strong> o sol forte gera bastante eletricidade limpa. Sobra pouca necessidade de acionar outras usinas e, às vezes, parte dessa energia acaba cortada (<em>curtailment</em>).</li>\n<li><strong>Fim da tarde (&quot;pescoço do pato&quot;):</strong> entre 17h e 19h, o sol desaparece justo quando as famílias ligam luzes, chuveiros e ar-condicionado. Em apenas duas horas, o restante do sistema precisa subir mais de <strong>4.200 MW</strong> no Nordeste para cobrir o vazio solar.</li>\n</ul>\n<p><img src=\"/images/article/figura1_curva_do_pato.png\" alt=\"Figura 1 — O Fenômeno da Curva do Pato no SIN\" /></p>\n<p class=\"figure-caption\"><strong>Figura 1</strong> — Perfil diário no SIN: ao entardecer, a queda solar soma-se ao pico de consumo e forma o \"pescoço do pato\". <em>Fonte: Elaborado pelo autor (2026), com dados do ONS.</em></p>\n<h2><span id=\"2-energia-vs-potência\"></span>2. ENERGIA VS. POTÊNCIA</h2>\n<p>Na disciplina de <strong>Meios Energéticos</strong>, duas medidas explicam por que essa troca rápida no fim da tarde importa tanto:</p>\n<ul>\n<li><strong>Energia (MWh):</strong> é o <em>volume total</em> produzido ao longo das horas — comparável ao tamanho de uma caixa d'água.</li>\n<li><strong>Potência (MW):</strong> é a <em>rapidez instantânea</em> de entrega — comparável à largura do cano na hora do aperto.</li>\n</ul>\n<p>Solar e eólica entregam bastante energia limpa, mas dependem do clima. Por isso, o <strong>Sistema Interligado Nacional (SIN)</strong> combina fontes complementares (Tabela 1) e conecta <strong>quatro grandes regiões</strong> (Norte, Nordeste, Sudeste/Centro-Oeste e Sul) por linhas de alta tensão para equilibrar oferta e consumo em tempo real a <strong>60,00 Hz</strong>.</p>\n<p><strong>Tabela 1</strong> — Comparação simples dos principais meios energéticos no Brasil.</p>\n<div class=\"table-wrapper\"><table class=\"article-table\">\n<thead>\n<tr>\n<th>Meio Energético</th>\n<th>Função principal</th>\n<th>Vantagem</th>\n<th>Limitação</th>\n</tr>\n</thead>\n<tbody>\n<tr>\n<td><strong>Hidrelétrica</strong></td>\n<td>Equilíbrio e reserva rápida</td>\n<td>Responde em minutos</td>\n<td>Depende das chuvas</td>\n</tr>\n<tr>\n<td><strong>Solar</strong></td>\n<td>Geração diurna barata</td>\n<td>Limpa e previsível pelo sol</td>\n<td>Zera ao anoitecer</td>\n</tr>\n<tr>\n<td><strong>Eólica</strong></td>\n<td>Produção forte no Nordeste</td>\n<td>Baixo custo e renovável</td>\n<td>Varia com frentes e ventos</td>\n</tr>\n<tr>\n<td><strong>Baterias (BESS)</strong></td>\n<td>Estoque de curto prazo</td>\n<td>Entrega rápida às 18h</td>\n<td>Custo maior no pico</td>\n</tr>\n<tr>\n<td><strong>Termelétrica</strong></td>\n<td>Retaguarda de segurança</td>\n<td>Não depende do clima</td>\n<td>Combustível caro e emissões</td>\n</tr>\n</tbody>\n</table></div>\n<p><em>Fonte: Elaborado pelo autor (2026), com base nos Procedimentos de Rede do ONS [4].</em></p>\n<h2><span id=\"3-previsão-e-baterias\"></span>3. PREVISÃO E BATERIAS</h2>\n<p>Apostar em <strong>um único número fixo</strong> para a hora seguinte é arriscado: se o vento mudar ou uma nuvem cobrir o sol antes do esperado, pode faltar reserva de potência. Por isso, o sistema calcula <strong>um cenário central esperado (P50)</strong> junto com <strong>uma faixa de segurança (P10 a P90)</strong> — parecida com a margem de erro de uma previsão do tempo.</p>\n<p>Em dias calmos, a faixa fica estreita; com clima instável, ela se alarga para alertar o operador. Testado com dados do ONS (2023–2026), o modelo reduziu em <strong>52,8%</strong> o erro horário na eólica do Nordeste e manteve cobertura acima de <strong>80%</strong> nas <strong>16 séries avaliadas</strong> (4 fontes × 4 regiões) [1, 2, 3].</p>\n<p>Para suavizar a subida do entardecer, a plataforma simula também <strong>baterias (BESS)</strong> integradas às hidrelétricas (Figura 2): carrega-se o sistema com a sobra solar do meio-dia e descarrega-se às 18h, reduzindo custos de reserva em <strong>49,8%</strong> no cenário nordestino simulado.</p>\n<p><img src=\"/images/article/figura15_print_despacho_bess.png\" alt=\"Figura 2 — Otimização com Baterias (BESS) e Hidrelétricas\" /></p>\n<p class=\"figure-caption\"><strong>Figura 2</strong> — Painel de simulação no Cockpit ONS-SIN: uso coordenado de baterias e água reduz em 49,8% o custo operacional frente ao cenário base. <em>Fonte: Elaborado pelo autor (2026).</em></p>\n<h2><span id=\"4-o-sistema-cockpit-sin\"></span>4. O SISTEMA COCKPIT-SIN</h2>\n<p>Para facilitar o uso prático, o <strong>Cockpit ONS-SIN</strong> e o coordenador <strong>Hermes Orchestrator</strong> dividem o trabalho em pequenos módulos digitais (&quot;agentes&quot;), ilustrados na Figura 3:</p>\n<ol>\n<li><strong>Coleta de Dados:</strong> lê automaticamente registros públicos do ONS [3].</li>\n<li><strong>Clima:</strong> acompanha previsões de vento, temperatura e radiação solar.</li>\n<li><strong>Previsão (16 modelos):</strong> estima o valor esperado (<strong>P50</strong>) por fonte e região.</li>\n<li><strong>Margem de Segurança:</strong> ajusta a largura da faixa (<strong>P10–P90</strong>) conforme o risco.</li>\n<li><strong>Alertas:</strong> sinaliza antecipadamente subidas ou quedas bruscas de potência.</li>\n</ol>\n<p>Quando usado sem servidor local, o sistema ativa <strong>Dados Simulados</strong> para exploração interativa no navegador.</p>\n<p><img src=\"/images/article/figura14_arquitetura_multi_agente.png\" alt=\"Figura 3 — Arquitetura Modular do Cockpit ONS-SIN\" /></p>\n<p class=\"figure-caption\"><strong>Figura 3</strong> — Arquitetura modular (Figura 14 na Versão Estendida) integrando dados, clima, previsão e alertas. <em>Fonte: Elaborado pelo autor (2026).</em></p>\n<h2><span id=\"5-conclusão\"></span>5. CONCLUSÃO</h2>\n<p>O desafio elétrico do Brasil deixou de ser apenas gerar energia limpa: agora é coordenar <strong>potência rápida</strong> para atravessar o entardecer da Curva do Pato com segurança. Unindo previsão com margem de risco, baterias e visualização clara, o <strong>Cockpit ONS-SIN</strong> aproxima dados públicos e operação inteligente de forma acessível. Para equações matemáticas completas e validação estatística detalhada, acesse a <strong>Versão Estendida</strong> no topo da página.</p>\n<h2><span id=\"referências\"></span>REFERÊNCIAS</h2>\n<p>[1] CUI, M. et al. Characterizing and Analyzing Ramping Events in Wind Power, Solar Power, Load, and Netload. <em>Renewable Energy</em>, v. 111, p. 227–244, 2017.</p>\n<p>[2] KE, G. et al. LightGBM: A Highly Efficient Gradient Boosting Decision Tree. <em>NeurIPS</em>, v. 30, p. 3146–3154, 2017.</p>\n<p>[3] ONS. <em>Dados Abertos de Geração Horária por Usina</em>. Disponível em: https://dadosabertos.ons.org.br/. Acesso em: out. 2026.</p>\n<p>[4] ONS. <em>Procedimentos de Rede — Módulo 5: Reserva de Regulação</em>. Versão 2024. Brasília: ONS.</p>\n";
