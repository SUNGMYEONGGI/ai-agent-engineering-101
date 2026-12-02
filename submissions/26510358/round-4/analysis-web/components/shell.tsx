'use client';
// The page frame: a narrow sidebar (shadcn dashboard-01), a page header with the view's tabs on the left and its period and
// refresh on the right, and a non-modal detail panel on the right that keeps the list usable (Langfuse trace view).
import React, {useEffect, useRef} from 'react';
import {ArrowLeft, Bot, ChartNoAxesCombined, RefreshCw, Store, Users, Wrench, X} from 'lucide-react';
import {NAMES, useCanonicalHash, useRoute, type View} from '@/lib/store';
import {cn, hhmm} from '@/lib/util';
import {Button} from './ui';
import Pnl from '@/views/pnl';
import Shop from '@/views/shop';
import Customers from '@/views/customers';
import Agent from '@/views/agent';
import Tools from '@/views/tools';

const NAV: [View, React.ElementType][] = [['pnl', ChartNoAxesCombined], ['shop', Store], ['customers', Users], ['agent', Bot], ['tools', Wrench]];
const VIEWS: Record<View, React.ComponentType> = {pnl: Pnl, shop: Shop, customers: Customers, agent: Agent, tools: Tools};

export default function Shell() {
  useCanonicalHash();
  const {view, st, go} = useRoute();
  useEffect(() => { document.title = NAMES[view] + ' · Hermes Shop 분석' }, [view]);
  // Esc closes the detail panel and puts focus back on the row that opened it
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key !== 'Escape' || !st.sel || t?.matches?.('input,select,textarea')) return;
      e.preventDefault(); const sel = st.sel; go({sel: ''}, true); refocus(sel);
    };
    addEventListener('keydown', k); return () => removeEventListener('keydown', k);
  }, [st.sel, go]);
  const V = VIEWS[view];
  return <div className="min-h-dvh lg:grid lg:grid-cols-[184px_minmax(0,1fr)]">
    <aside className="border-b bg-card lg:sticky lg:top-0 lg:h-dvh lg:border-b-0 lg:border-r">
      <div className="flex h-14 items-center gap-2 px-4 lg:px-3">
        <a href="/" className="inline-flex h-8 w-8 items-center justify-center rounded-md hover:bg-muted" aria-label="대화 화면으로"><ArrowLeft size={16} /></a>
        <span className="text-sm font-semibold">Hermes Shop 분석</span>
      </div>
      <nav aria-label="분석 메뉴" className="flex gap-1 overflow-x-auto px-3 pb-2 lg:flex-col lg:pb-0">
        {NAV.map(([v, Icon]) => <a key={v} href={'#' + v} aria-current={v === view ? 'page' : undefined}
          className={cn('flex h-9 shrink-0 items-center gap-2.5 rounded-md px-2.5 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground',
            v === view && 'bg-muted text-foreground')}><Icon size={16} aria-hidden />{NAMES[v]}</a>)}
      </nav>
    </aside>
    <main className="min-w-0"><V key={view} /></main>
  </div>;
}

export function refocus(id: string) {
  requestAnimationFrame(() => (document.querySelector(`[data-id="${CSS.escape(id)}"]`) as HTMLElement | null)?.focus());
}

// title and tabs on the left; the view's period and refresh on the right; the data time that matters for a decision
export function PageHead({title, desc, right, tabs, asOf, onRefresh, busy}: {title: string; desc?: React.ReactNode; right?: React.ReactNode; tabs?: React.ReactNode; asOf?: string; onRefresh?: () => void; busy?: boolean}) {
  return <header className="grid gap-3">
    <div className="flex flex-wrap items-end gap-x-4 gap-y-2">
      <div className="min-w-0 flex-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {desc && <p className="mt-1 text-[13px] text-muted-foreground">{desc}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {asOf && <span className="text-xs text-muted-foreground tnum">{asOf}</span>}
        {right}
        {onRefresh && <Button size="sm" onClick={onRefresh} aria-label="새로고침" disabled={busy}><RefreshCw size={14} className={cn(busy && 'animate-spin')} />새로고침</Button>}
      </div>
    </div>
    {tabs}
  </header>;
}

// a view body with an optional right-hand detail panel; the panel never blocks the list on wide screens
export function WithDetail({children, detail, title, onClose}: {children: React.ReactNode; detail: React.ReactNode | null; title?: React.ReactNode; onClose: () => void}) {
  const close = useRef<HTMLButtonElement>(null), body = useRef<HTMLDivElement>(null);
  const open = detail != null;
  useEffect(() => {
    if (!open) return;
    body.current?.scrollTo(0, 0);
    if (innerWidth < 1280) close.current?.focus();
  }, [open, title]);
  return <div className={cn('xl:grid', open && 'xl:grid-cols-[minmax(0,1fr)_420px]')}>
    <div className="min-w-0 px-4 py-6 sm:px-6 lg:px-8">{children}</div>
    {open && <aside aria-label="상세" className="fixed inset-0 z-30 flex flex-col bg-card sm:left-auto sm:w-[440px] sm:border-l sm:shadow-xl xl:sticky xl:top-0 xl:z-auto xl:h-dvh xl:w-auto xl:shadow-none">
      <div className="flex h-14 shrink-0 items-center gap-2 border-b px-5">
        <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold">{title}</h2>
        <Button ref={close as any} variant="ghost" size="sm" onClick={onClose} aria-label="상세 닫기 (Esc)"><X size={16} />닫기</Button>
      </div>
      <div ref={body} className="grid flex-1 content-start gap-6 overflow-y-auto px-5 py-5">{detail}</div>
    </aside>}
  </div>;
}

// shown above a view when the last refresh failed but older numbers are still on screen
export function Stale({entries, onRetry}: {entries: {data?: any; error?: string; at?: number}[]; onRetry: () => void}) {
  const e = entries.find(x => x.error && x.data);
  if (!e) return null;
  return <div role="status" className="flex flex-wrap items-center gap-2 rounded-lg border border-warning/30 bg-warning-soft px-4 py-2.5 text-[13px] text-warning">
    갱신하지 못했습니다: {e.error}. {e.at ? hhmm(e.at) + '에 받은' : '이전'} 데이터를 보여 줍니다.
    <Button size="sm" onClick={onRetry}>다시 시도</Button>
  </div>;
}
