/**
 * ArticleLandingView — Página Inicial Acadêmica (Preto e Branco)
 * Suporta dois modos:
 * 1. "Versão de Leitura" (Artigo de Leitura — Nova Página Inicial padrão)
 * 2. "Versão Estendida" (Artigo Científico Completo com toda a análise técnica detalhada)
 *
 * Menu Superior:
 * - Seletor de modo: [Versão de Leitura | Versão Estendida]
 * - Botão "Acessar" para entrar no Cockpit ONS-SIN
 * - Navegação bidirecional e consecutiva entre leitura e estendido.
 */

import { useState, useEffect, useRef } from 'react';
import { ARTICLE_TOC, ARTICLE_HTML, type ArticleTocItem } from '../../data/articleData';
import { READING_ARTICLE_TOC, READING_ARTICLE_HTML } from '../../data/readingArticleData';
import { ArrowRight, BookOpen, Menu, X, ArrowUp, FileText, Compass, Presentation, ExternalLink } from 'lucide-react';
import 'katex/dist/katex.min.css';

export type ArticleMode = 'reading' | 'extended' | 'presentation';

interface ArticleLandingViewProps {
  onAccess: () => void;
  activeMode?: ArticleMode;
  onModeChange?: (mode: ArticleMode) => void;
}

export function ArticleLandingView({
  onAccess,
  activeMode = 'reading',
  onModeChange,
}: ArticleLandingViewProps) {
  const [mode, setMode] = useState<ArticleMode>(activeMode);
  const [activeId, setActiveId] = useState<string>('topo-artigo');
  const [sidebarOpenMobile, setSidebarOpenMobile] = useState<boolean>(false);
  const articleContainerRef = useRef<HTMLDivElement>(null);

  // Sincroniza estado interno caso activeMode mude externamente (ex.: via hash no App)
  useEffect(() => {
    if (activeMode && activeMode !== mode) {
      setMode(activeMode);
    }
  }, [activeMode]);

  const isReading = mode === 'reading';
  const isExtended = mode === 'extended';
  const isPresentation = mode === 'presentation';
  const currentToc: ArticleTocItem[] = isReading ? READING_ARTICLE_TOC : ARTICLE_TOC;
  const currentHtml: string = isReading ? READING_ARTICLE_HTML : ARTICLE_HTML;

  // Troca de modo com scroll suave ao topo e atualização de estado
  const switchMode = (newMode: ArticleMode) => {
    if (newMode === mode) return;
    setMode(newMode);
    if (onModeChange) {
      onModeChange(newMode);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
    setActiveId('topo-artigo');
    setSidebarOpenMobile(false);
  };

  // Scroll spy para destacar no sumário a seção atualmente visível
  useEffect(() => {
    const handleScroll = () => {
      const headings = currentToc
        .map((item) => document.getElementById(item.id))
        .filter(Boolean) as HTMLElement[];

      const scrollPos = window.scrollY + 120;
      let currentActive = headings[0]?.id || 'topo-artigo';

      for (let i = 0; i < headings.length; i++) {
        const h = headings[i];
        if (h.offsetTop <= scrollPos) {
          currentActive = h.id;
        } else {
          break;
        }
      }
      setActiveId(currentActive);
    };

    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, [currentToc]);

  // Ao alterar o modo, rola para o topo
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    setActiveId('topo-artigo');
  }, [mode]);

  const scrollToHeading = (id: string) => {
    setSidebarOpenMobile(false);
    const target = document.getElementById(id);
    if (target) {
      const topOffset = target.getBoundingClientRect().top + window.scrollY - 70;
      window.scrollTo({ top: Math.max(0, topOffset), behavior: 'smooth' });
    }
  };

  const scrollToTop = () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-white text-neutral-900 font-serif selection:bg-neutral-200 selection:text-black">
      {/* Barra Superior Fixa (Header PB com seletor de Versão e botão Acessar) */}
      <header className="sticky top-0 z-50 h-14 bg-white/95 backdrop-blur-sm border-b border-neutral-300 px-3 sm:px-6 lg:px-8 flex items-center justify-between font-sans">
        {/* Lado Esquerdo: Botão Mobile + Identidade e Título do Artigo */}
        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
          <button
            type="button"
            onClick={() => setSidebarOpenMobile(!sidebarOpenMobile)}
            className="p-1.5 rounded border border-neutral-300 md:hidden text-neutral-700 hover:text-black hover:bg-neutral-100"
            aria-label="Abrir sumário"
          >
            {sidebarOpenMobile ? <X size={18} /> : <Menu size={18} />}
          </button>

          <div className="flex items-center gap-2 text-neutral-800 min-w-0">
            {isPresentation ? (
              <Presentation size={16} className="text-neutral-900 shrink-0" />
            ) : (
              <BookOpen size={16} className="text-neutral-900 shrink-0" />
            )}
            <span className="text-[11px] sm:text-xs font-semibold uppercase tracking-wider text-neutral-700 hidden sm:inline whitespace-nowrap">
              {isPresentation
                ? 'Apresentação (10 min)'
                : isReading
                ? 'Versão de Leitura'
                : 'Versão Estendida'}
            </span>
            <span className="text-neutral-400 hidden sm:inline">·</span>
            <span className="text-xs text-neutral-600 truncate max-w-[170px] sm:max-w-xs md:max-w-sm lg:max-w-md">
              {isPresentation
                ? 'Apresentação Interativa com Motion Design e Cronômetro de Ritmo'
                : isReading
                ? 'Prevendo a Curva do Pato no Brasil · Leitura Acessível (Luiz Antonio Goes Junior)'
                : 'Análise Técnica Detalhada · Artigo Completo (16 Alvos)'}
            </span>
          </div>
        </div>

        {/* Lado Direito: Seletor de Versão [Leitura | Estendida | Apresentação] + Botão ACESSAR */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          {/* Seletor de Modo: Versão de Leitura vs Versão Estendida vs Apresentação */}
          <div
            className="flex items-center bg-neutral-100 border border-neutral-300 rounded-lg p-0.5"
            role="tablist"
            aria-label="Alternar versão ou apresentação"
          >
            <button
              type="button"
              role="tab"
              aria-selected={isReading}
              onClick={() => switchMode('reading')}
              className={`flex items-center gap-1.5 px-2.5 sm:px-3 py-1 rounded-md text-xs font-semibold transition-all ${
                isReading
                  ? 'bg-black text-white shadow-xs'
                  : 'text-neutral-600 hover:text-black hover:bg-neutral-200/60'
              }`}
              title="Exibir Artigo em Versão de Leitura (Acessível · ~4 páginas)"
            >
              <BookOpen size={13} />
              <span className="hidden sm:inline">Versão de </span>
              <span>Leitura</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={isExtended}
              onClick={() => switchMode('extended')}
              className={`flex items-center gap-1.5 px-2.5 sm:px-3 py-1 rounded-md text-xs font-semibold transition-all ${
                isExtended
                  ? 'bg-black text-white shadow-xs'
                  : 'text-neutral-600 hover:text-black hover:bg-neutral-200/60'
              }`}
              title="Exibir Versão Estendida (Análise Técnica Detalhada & Completa)"
            >
              <FileText size={13} />
              <span className="hidden sm:inline">Versão </span>
              <span>Estendida</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={isPresentation}
              onClick={() => switchMode('presentation')}
              className={`flex items-center gap-1.5 px-2.5 sm:px-3 py-1 rounded-md text-xs font-semibold transition-all ${
                isPresentation
                  ? 'bg-black text-white shadow-xs'
                  : 'text-neutral-600 hover:text-black hover:bg-neutral-200/60'
              }`}
              title="Abrir Apresentação Interativa (6 Slides · 10 Minutos com Motion e Roteiro)"
            >
              <Presentation size={13} />
              <span>Apresentação</span>
            </button>
          </div>

          <div className="h-6 w-px bg-neutral-300 hidden sm:block" aria-hidden="true" />

          {/* Botão ACESSAR no canto superior direito para ir para o sistema */}
          <button
            type="button"
            onClick={onAccess}
            className="inline-flex items-center gap-1.5 sm:gap-2 px-3 sm:px-4 py-1.5 text-xs font-bold uppercase tracking-wider bg-black text-white rounded hover:bg-neutral-800 active:bg-neutral-950 transition-colors shadow-sm"
            aria-label="Acessar o Cockpit ONS-SIN"
            title="Ir para o Cockpit Operacional ONS-SIN"
          >
            <span>Acessar</span>
            <ArrowRight size={14} />
          </button>
        </div>
      </header>

      {/* Layout: Barra Lateral Esquerda com o Sumário + Conteúdo Principal do Artigo OU Apresentação Interativa */}
      {isPresentation ? (
        <div className="flex flex-col h-[calc(100vh-56px)] bg-white font-sans">
          {/* Sub-header de controle da Apresentação */}
          <div className="h-10 bg-neutral-50 border-b border-neutral-200 px-4 sm:px-6 flex items-center justify-between text-xs text-neutral-700 shrink-0">
            <div className="flex items-center gap-2">
              <span className="inline-block px-2 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200 text-[10px] font-bold uppercase tracking-wider">
                Apresentação Interativa · 10 Minutos · 6 Slides
              </span>
              <span className="hidden md:inline text-neutral-400">·</span>
              <span className="hidden md:inline text-neutral-500 text-[11px]">
                Navegue com [←] [→] · [S] Etapa · [N] Roteiro · [O] Grade · [T] Cronômetro
              </span>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => switchMode('reading')}
                className="text-neutral-600 hover:text-black transition-colors flex items-center gap-1 text-xs"
              >
                &larr; Voltar para Leitura
              </button>
              <a
                href="/apresentacao/index.html"
                target="_blank"
                rel="noopener noreferrer"
                className="px-2.5 py-1 rounded bg-neutral-900 hover:bg-neutral-800 text-white font-medium flex items-center gap-1.5 transition-colors text-xs"
                title="Abrir em Nova Aba em Tela Cheia"
              >
                <ExternalLink size={12} />
                <span>Nova Aba</span>
              </a>
            </div>
          </div>
          {/* Iframe da Apresentação Interativa */}
          <iframe
            src="/apresentacao/index.html"
            title="Apresentação Interativa de 10 Minutos (6 Slides)"
            className="flex-1 w-full border-0"
            allow="fullscreen"
          />
        </div>
      ) : (
        <div className="flex min-h-[calc(100vh-56px)]">
          {/* Barra Esquerda Lateral — Índice / Sumário (Desktop e Mobile Drawer) */}
          <aside
          className={`
            fixed md:sticky top-14 left-0 z-40
            w-72 md:w-80 h-[calc(100vh-56px)]
            bg-neutral-50 border-r border-neutral-200
            p-4 overflow-y-auto font-sans
            transition-transform duration-200 ease-in-out
            ${sidebarOpenMobile ? 'translate-x-0 shadow-2xl' : '-translate-x-full md:translate-x-0'}
          `}
          aria-label="Sumário do Artigo"
        >
          <div className="pb-3 border-b border-neutral-200">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-bold uppercase tracking-wider text-neutral-800">
                {isReading ? 'Sumário · Leitura' : 'Sumário · Estendido'}
              </h2>
              <span className="text-[10px] text-neutral-500 font-mono">
                {currentToc.length} tópicos
              </span>
            </div>
            <p className="text-[11px] text-neutral-500 mt-1">
              {isReading
                ? 'Leitura Acessível (~4 páginas)'
                : 'Análise Técnica Detalhada (v2.0)'}
            </p>
          </div>

          {/* Lista de tópicos com scroll spy */}
          <nav className="mt-3 space-y-1" aria-label="Navegação por seções">
            {currentToc.map((item: ArticleTocItem) => {
              const isActive = activeId === item.id;
              const isLevel2 = item.level === 2;
              const isLevel3 = item.level === 3;
              const isSub = item.level >= 4;

              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => scrollToHeading(item.id)}
                  className={`
                    w-full text-left rounded px-2 py-1 transition-all text-xs block truncate leading-tight cursor-pointer
                    ${isLevel2 ? 'font-bold uppercase tracking-wide text-neutral-900 mt-2.5 pt-1 border-t border-neutral-200/60 first:border-0 first:mt-0' : ''}
                    ${isLevel3 ? 'pl-4 text-neutral-700 font-normal hover:text-black' : ''}
                    ${isSub ? 'pl-6 text-neutral-500 text-[11px] hover:text-black' : ''}
                    ${isActive ? 'bg-neutral-200/70 text-black font-semibold border-l-2 border-black pl-2' : 'hover:bg-neutral-100'}
                  `}
                  title={item.title}
                >
                  {item.title}
                </button>
              );
            })}
          </nav>

          {/* Card inferior na barra lateral para alternar rapidamente entre leitura e estendida */}
          <div className="mt-6 pt-4 border-t border-neutral-200">
            <div className="p-3 bg-white rounded border border-neutral-200 text-xs">
              <p className="font-semibold text-neutral-800 mb-1 flex items-center gap-1.5">
                <Compass size={13} />
                <span>{isReading ? 'Deseja maior rigor?' : 'Prefere leitura rápida?'}</span>
              </p>
              <p className="text-[11px] text-neutral-500 mb-2.5 leading-relaxed">
                {isReading
                  ? 'Acesse equações matemáticas integrais, apêndices e validação empírica nos 16 alvos.'
                  : 'Consulte a versão de leitura acessível (~4 páginas) sobre a curva do pato e os meios energéticos.'}
              </p>
              <button
                type="button"
                onClick={() => switchMode(isReading ? 'extended' : 'reading')}
                className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded border border-neutral-300 hover:bg-neutral-100 text-neutral-900 transition-colors"
              >
                <span>{isReading ? 'Ver Versão Estendida' : 'Ver Versão de Leitura'}</span>
                <ArrowRight size={13} />
              </button>
            </div>
          </div>
        </aside>

        {/* Backdrop para mobile */}
        {sidebarOpenMobile && (
          <div
            className="fixed inset-0 bg-black/30 z-30 md:hidden"
            onClick={() => setSidebarOpenMobile(false)}
            aria-hidden="true"
          />
        )}

        {/* Conteúdo do Artigo */}
        <main className="flex-1 min-w-0 px-4 sm:px-10 lg:px-16 py-8 pb-24 bg-white flex justify-center">
          <div className="w-full max-w-4xl text-neutral-900 leading-relaxed">
            {/* Banner Informativo Superior com atalho de troca de versão e acesso ao sistema */}
            {isReading ? (
              <div className="mb-8 p-4 border border-neutral-300 bg-neutral-50 text-xs font-sans text-neutral-700 rounded flex flex-wrap items-center justify-between gap-3 shadow-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="inline-block px-2 py-0.5 bg-black text-white text-[10px] font-bold uppercase tracking-wider rounded">
                      Página Inicial · Versão de Leitura
                    </span>
                    <span className="font-semibold text-neutral-900">
                      Leitura Acessível (~4 páginas) · Luiz Antonio Goes Junior (RA: 183019) · Engenharia Civil (Aluno Especial)
                    </span>
                  </div>
                  <p className="text-neutral-600">
                    Explicação direta e fácil de acompanhar sobre a Curva do Pato, os meios energéticos do Brasil e o papel do Cockpit ONS-SIN. Para o manuscrito científico completo com equações e tabelas nos 16 alvos, alterne para a{' '}
                    <button
                      type="button"
                      onClick={() => switchMode('extended')}
                      className="font-bold underline text-black hover:text-neutral-700 cursor-pointer"
                    >
                      Versão Estendida
                    </button>
                    .
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0 flex-wrap">
                  <button
                    type="button"
                    onClick={() => switchMode('extended')}
                    className="px-3 py-1.5 text-xs font-semibold border border-neutral-300 rounded bg-white text-neutral-800 hover:bg-neutral-100 hover:text-black transition-colors"
                  >
                    Ver Versão Estendida &rarr;
                  </button>
                  <button
                    type="button"
                    onClick={onAccess}
                    className="px-3 py-1.5 text-xs font-bold bg-black text-white rounded hover:bg-neutral-800 transition-colors"
                  >
                    Entrar no Cockpit &rarr;
                  </button>
                </div>
              </div>
            ) : (
              <div className="mb-8 p-4 border border-neutral-300 bg-neutral-50 text-xs font-sans text-neutral-700 rounded flex flex-wrap items-center justify-between gap-3 shadow-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="inline-block px-2 py-0.5 bg-neutral-800 text-white text-[10px] font-bold uppercase tracking-wider rounded">
                      Versão Estendida · Análise Técnica Detalhada
                    </span>
                    <span className="font-semibold text-neutral-900">
                      Manuscrito Completo v2.0
                    </span>
                  </div>
                  <p className="text-neutral-600">
                    Contém formulação matemática integral, derivações, tabelas empíricas nos 16 alvos e apêndices. Para retornar ao guia acessível, alterne para a{' '}
                    <button
                      type="button"
                      onClick={() => switchMode('reading')}
                      className="font-bold underline text-black hover:text-neutral-700 cursor-pointer"
                    >
                      Versão de Leitura
                    </button>
                    .
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0 flex-wrap">
                  <button
                    type="button"
                    onClick={() => switchMode('reading')}
                    className="px-3 py-1.5 text-xs font-semibold border border-neutral-300 rounded bg-white text-neutral-800 hover:bg-neutral-100 hover:text-black transition-colors"
                  >
                    &larr; Voltar para Leitura
                  </button>
                  <button
                    type="button"
                    onClick={onAccess}
                    className="px-3 py-1.5 text-xs font-bold bg-black text-white rounded hover:bg-neutral-800 transition-colors"
                  >
                    Entrar no Cockpit &rarr;
                  </button>
                </div>
              </div>
            )}

            {/* Artigo Renderizado em HTML */}
            <article
              ref={articleContainerRef}
              className="article-body prose-neutral"
              dangerouslySetInnerHTML={{ __html: currentHtml }}
            />

            {/* Rodapé do Artigo com Troca de Versão, Voltar ao Topo e Acessar */}
            <footer className="mt-16 pt-8 border-t-2 border-neutral-300 font-sans flex flex-wrap items-center justify-between gap-4 text-xs text-neutral-600">
              <div>
                <p className="font-semibold text-neutral-800">
                  {isReading
                    ? 'Prevendo a Curva do Pato no Brasil: Como Equilibrar Energia Solar, Vento e Baterias no SIN'
                    : 'Previsão Probabilística de Rampas Energéticas Multi-Fonte no SIN · Manuscrito de Defesa'}
                </p>
                <p className="text-neutral-500 mt-0.5">
                  {isReading
                    ? 'Luiz Antonio Goes Junior (RA: 183019) · Engenharia Civil (Aluno Especial · UNICAMP) · Versão de Leitura (~4 páginas)'
                    : 'Versão Estendida Oficial · Rigor Científico e Plataforma de Despacho Operacional'}
                </p>
              </div>

              <div className="flex items-center gap-2 sm:gap-3 flex-wrap">
                <button
                  type="button"
                  onClick={() => switchMode('presentation')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-neutral-300 rounded text-neutral-800 hover:text-black hover:bg-neutral-100 font-medium"
                >
                  <Presentation size={13} />
                  <span>Apresentação (10 min)</span>
                </button>
                <button
                  type="button"
                  onClick={() => switchMode(isReading ? 'extended' : 'reading')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-neutral-300 rounded text-neutral-800 hover:text-black hover:bg-neutral-100 font-medium"
                >
                  <FileText size={13} />
                  <span>{isReading ? 'Ir para Versão Estendida' : 'Voltar para Leitura'}</span>
                </button>
                <button
                  type="button"
                  onClick={scrollToTop}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-neutral-300 rounded text-neutral-700 hover:text-black hover:bg-neutral-100"
                >
                  <ArrowUp size={13} />
                  <span>Topo</span>
                </button>
                <button
                  type="button"
                  onClick={onAccess}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 bg-black text-white rounded font-bold hover:bg-neutral-800"
                >
                  <span>Acessar Solução ONS-SIN</span>
                  <ArrowRight size={13} />
                </button>
              </div>
            </footer>
          </div>
        </main>
      </div>
      )}

      {/* Estilos CSS dedicados para Preto e Branco (PB), Tabelas e Citações Clássicas */}
      <style>{`
        .article-body {
          font-family: 'Georgia', 'Times New Roman', Times, serif;
          font-size: 15.5px;
          line-height: 1.75;
          color: #1a1a1a;
        }

        .article-body h1 {
          font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
          font-size: 24px;
          font-weight: 800;
          line-height: 1.25;
          margin-top: 1.8rem;
          margin-bottom: 1rem;
          color: #000000;
          text-transform: uppercase;
          letter-spacing: -0.01em;
          border-bottom: 2px solid #000000;
          padding-bottom: 0.5rem;
        }

        .article-body h2 {
          font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
          font-size: 19px;
          font-weight: 700;
          line-height: 1.35;
          margin-top: 2.2rem;
          margin-bottom: 0.8rem;
          color: #000000;
          border-bottom: 1px solid #d4d4d4;
          padding-bottom: 0.35rem;
          text-transform: uppercase;
        }

        .article-body h3 {
          font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
          font-size: 16px;
          font-weight: 700;
          line-height: 1.4;
          margin-top: 1.6rem;
          margin-bottom: 0.6rem;
          color: #171717;
        }

        .article-body h4 {
          font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
          font-size: 14.5px;
          font-weight: 600;
          margin-top: 1.3rem;
          margin-bottom: 0.4rem;
          color: #262626;
        }

        .article-body p {
          margin-top: 0.85rem;
          margin-bottom: 0.85rem;
          text-align: justify;
        }

        .article-body ul, .article-body ol {
          margin-top: 0.6rem;
          margin-bottom: 0.8rem;
          padding-left: 1.5rem;
        }

        .article-body ul {
          list-style-type: disc;
        }

        .article-body ol {
          list-style-type: decimal;
        }

        .article-body li {
          margin-top: 0.25rem;
          margin-bottom: 0.25rem;
        }

        .article-body blockquote, .article-quote {
          margin-top: 1rem;
          margin-bottom: 1rem;
          padding: 0.6rem 1rem;
          border-left: 3px solid #000000;
          background-color: #f7f7f7;
          color: #333333;
          font-style: italic;
        }

        .article-body hr {
          border: 0;
          border-top: 1px solid #d4d4d4;
          margin: 2rem 0;
        }

        .article-body strong {
          color: #000000;
          font-weight: 700;
        }

        .article-body em {
          font-style: italic;
        }

        .article-body code {
          font-family: 'JetBrains Mono', 'Courier New', Courier, monospace;
          font-size: 13px;
          background-color: #f0f0f0;
          padding: 0.15rem 0.35rem;
          border-radius: 3px;
          color: #111111;
        }

        .article-body pre {
          background-color: #f7f7f7;
          border: 1px solid #d4d4d4;
          padding: 0.85rem;
          border-radius: 4px;
          overflow-x: auto;
          margin: 1rem 0;
          font-size: 12.5px;
          line-height: 1.5;
        }

        .article-body pre code {
          background-color: transparent;
          padding: 0;
        }

        /* Tabelas em Preto e Branco Acadêmico */
        .table-wrapper {
          width: 100%;
          overflow-x: auto;
          margin: 1.4rem 0;
        }

        .article-table {
          width: 100%;
          border-collapse: collapse;
          font-family: system-ui, -apple-system, sans-serif;
          font-size: 12.5px;
          line-height: 1.45;
          text-align: left;
          border-top: 2px solid #000000;
          border-bottom: 2px solid #000000;
        }

        .article-table th {
          background-color: #f3f3f3;
          color: #000000;
          font-weight: 700;
          padding: 6px 10px;
          border-bottom: 1px solid #000000;
          vertical-align: bottom;
        }

        .article-table td {
          padding: 6px 10px;
          border-bottom: 1px solid #e0e0e0;
          vertical-align: top;
          color: #222222;
        }

        .article-table tbody tr:hover {
          background-color: #f9f9f9;
        }

        .article-link {
          color: #000000;
          text-decoration: underline;
          text-underline-offset: 2px;
        }

        .article-link:hover {
          color: #555555;
        }

        /* Imagens e Legendas Acadêmicas */
        .article-body img {
          display: block;
          max-width: 100%;
          height: auto;
          margin: 1.8rem auto 1.8rem auto;
          border-radius: 4px;
          border: 1px solid #d4d4d4;
          box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
          background-color: #ffffff;
        }

        .figure-caption {
          font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
          font-size: 13px !important;
          line-height: 1.5 !important;
          color: #525252 !important;
          text-align: center !important;
          margin-top: 1.8rem !important;
          margin-bottom: 0.5rem !important;
          padding: 0 1rem !important;
        }

        .figure-caption + p > img {
          margin-top: 0.4rem !important;
        }

        p:has(> img) {
          margin-bottom: 0.4rem !important;
        }

        p:has(> img) + .figure-caption {
          margin-top: 0.4rem !important;
          margin-bottom: 2rem !important;
        }

        .figure-caption strong {
          color: #171717 !important;
          font-weight: 600 !important;
        }

        /* KaTeX ajustes */
        .katex-display {
          margin: 1rem 0 !important;
          overflow-x: auto;
          overflow-y: hidden;
          padding: 0.3rem 0;
        }
      `}</style>
    </div>
  );
}
