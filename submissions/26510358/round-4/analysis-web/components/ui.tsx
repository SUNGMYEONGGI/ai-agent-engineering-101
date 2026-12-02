'use client';
// shadcn/ui-style building blocks (Button, Card, Badge, Tabs, Table, Input, Select), written out here instead of
// generated, so the export has no extra runtime. Class names follow shadcn's new-york look on the Zinc tokens.
import React from 'react';
import {cn, num} from '@/lib/util';

export function Button({variant = 'outline', size = 'md', className, ...p}: React.ComponentProps<'button'> & {variant?: 'primary' | 'outline' | 'ghost' | 'link'; size?: 'sm' | 'md'}) {
  return <button type="button" {...p} className={cn(
    'inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md font-medium transition-colors disabled:opacity-50 disabled:pointer-events-none cursor-pointer',
    size === 'sm' ? 'h-8 px-3 text-[13px]' : 'h-9 px-3.5 text-sm',
    variant === 'primary' && 'bg-primary text-primary-foreground hover:bg-primary/90',
    variant === 'outline' && 'border bg-card hover:bg-muted',
    variant === 'ghost' && 'hover:bg-muted',
    variant === 'link' && 'h-auto px-0 text-primary underline-offset-4 hover:underline',
    className)} />;
}
export function Card({title, desc, action, className, children, bodyClass}: {title?: React.ReactNode; desc?: React.ReactNode; action?: React.ReactNode; className?: string; children: React.ReactNode; bodyClass?: string}) {
  return <section className={cn('rounded-lg border bg-card min-w-0', className)}>
    {(title || action) && <header className="flex flex-wrap items-start gap-x-3 gap-y-1 px-5 pt-4">
      <div className="min-w-0 flex-1"><h2 className="text-[15px] font-semibold leading-6">{title}</h2>{desc && <p className="text-xs text-muted-foreground mt-0.5">{desc}</p>}</div>
      {action}
    </header>}
    <div className={cn('px-5 pb-5 pt-3', bodyClass)}>{children}</div>
  </section>;
}
const TONE = {neutral: 'bg-muted text-muted-foreground', primary: 'bg-accent text-accent-foreground', warn: 'bg-warning-soft text-warning',
  fail: 'bg-destructive-soft text-destructive', ok: 'bg-success-soft text-success', outline: 'border text-muted-foreground'};
export function Badge({tone = 'neutral', children, className}: {tone?: keyof typeof TONE; children: React.ReactNode; className?: string}) {
  return <span className={cn('inline-flex h-[22px] items-center rounded-sm px-2 text-xs font-medium whitespace-nowrap', TONE[tone], className)}>{children}</span>;
}
export function Seg({value, options, onChange, label}: {value: string; options: [string, React.ReactNode][]; onChange: (v: string) => void; label: string}) {
  return <div role="group" aria-label={label} className="inline-flex h-9 items-center rounded-md bg-muted p-1">
    {options.map(([v, l]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}
      className={cn('h-7 rounded-sm px-3 text-[13px] font-medium text-muted-foreground cursor-pointer', v === value && 'bg-card text-foreground shadow-sm')}>{l}</button>)}
  </div>;
}
export function Tabs({value, options, onChange}: {value: string; options: [string, string][]; onChange: (v: string) => void}) {
  return <div role="tablist" className="flex gap-1 overflow-x-auto border-b">
    {options.map(([v, l]) => <button key={v} type="button" role="tab" aria-selected={v === value} onClick={() => onChange(v)}
      className={cn('h-10 -mb-px whitespace-nowrap border-b-2 border-transparent px-3 text-sm font-medium text-muted-foreground hover:text-foreground cursor-pointer',
        v === value && 'border-primary text-foreground')}>{l}</button>)}
  </div>;
}
export function Chip({on, children, ...p}: React.ButtonHTMLAttributes<HTMLButtonElement> & {on?: boolean}) {
  return <button type="button" aria-pressed={!!on} {...p} className={cn('inline-flex h-8 items-center gap-1.5 rounded-md border border-dashed px-2.5 text-[13px] font-medium text-muted-foreground hover:bg-muted cursor-pointer',
    on && 'border-solid border-primary bg-accent text-accent-foreground')}>{children}</button>;
}
export function Search({value, onChange, placeholder}: {value: string; onChange: (v: string) => void; placeholder: string}) {
  const [v, setV] = React.useState(value);
  React.useEffect(() => setV(value), [value]);
  React.useEffect(() => { if (v === value) return; const t = setTimeout(() => onChange(v), 200); return () => clearTimeout(t) }, [v]);
  return <input type="search" value={v} onChange={e => setV(e.target.value)} placeholder={placeholder} aria-label={placeholder}
    className="h-8 w-full sm:w-60 rounded-md border bg-card px-2.5 text-[13px] placeholder:text-muted-foreground" />;
}
export function Select({value, options, onChange, label}: {value: string; options: [string, string][]; onChange: (v: string) => void; label: string}) {
  return <select value={value} onChange={e => onChange(e.target.value)} aria-label={label}
    className="h-8 rounded-md border bg-card px-2 text-[13px] cursor-pointer">{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>;
}
export function Toolbar({children, count}: {children: React.ReactNode; count?: React.ReactNode}) {
  return <div className="flex flex-wrap items-center gap-2">{children}{count && <div className="ml-auto text-[13px] text-muted-foreground tnum">{count}</div>}</div>;
}
export function Count({shown, total, unit, filtered, onReset, scope}: {shown: number; total: number; unit: string; filtered: boolean; onReset: () => void; scope?: string}) {
  return <span className="inline-flex items-center gap-2">{scope && <span>{scope} ·</span>}{num(shown)}{unit}{filtered && <>
    <span>/ {num(total)}{unit}</span><Button variant="link" size="sm" onClick={onReset}>초기화</Button></>}</span>;
}
export function Kpi({label, value, sub, tone, lead, onClick, on}: {label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: 'neg' | 'pos' | 'warn'; lead?: boolean; onClick?: () => void; on?: boolean}) {
  const Tag: any = onClick ? 'button' : 'div';
  return <Tag type={onClick ? 'button' : undefined} onClick={onClick} aria-pressed={onClick ? !!on : undefined}
    className={cn('min-w-0 rounded-lg border bg-card px-5 py-4 text-left', onClick && 'cursor-pointer hover:bg-muted/60', on && 'border-primary ring-1 ring-primary')}>
    <div className="text-[13px] font-medium text-muted-foreground">{label}</div>
    <div className={cn('mt-1 tnum font-semibold tracking-tight whitespace-nowrap', lead ? 'text-[30px] leading-9' : 'text-2xl',
      tone === 'neg' && 'text-destructive', tone === 'pos' && 'text-success', tone === 'warn' && 'text-warning')}>{value}</div>
    {sub && <div className="mt-1 text-xs text-muted-foreground">{sub}</div>}
  </Tag>;
}
export function DataTable({head, children, empty}: {head: [React.ReactNode, string?][]; children: React.ReactNode; empty?: React.ReactNode}) {
  const rows = React.Children.toArray(children).filter(Boolean);
  return <div className="overflow-x-auto rounded-lg border bg-card">
    <table className="w-full border-collapse text-sm">
      <thead><tr>{head.map(([h, cls], i) => <th key={i} className={cn('h-10 border-b px-4 text-left text-xs font-medium text-muted-foreground whitespace-nowrap', cls)}>{h}</th>)}</tr></thead>
      <tbody>{rows.length ? rows : <tr><td colSpan={head.length} className="px-4 py-8 text-center text-muted-foreground">{empty || '데이터가 없습니다.'}</td></tr>}</tbody>
    </table>
  </div>;
}
// a selectable row: click, Enter or Space opens it; ↑↓ move between rows
export function Row({id, sel, onOpen, children, className}: {id: string; sel: string; onOpen: (id: string) => void; children: React.ReactNode; className?: string}) {
  return <tr tabIndex={0} data-id={id} aria-selected={sel === id} onClick={() => onOpen(id)}
    onKeyDown={e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(id) }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const n = (e.key === 'ArrowDown' ? e.currentTarget.nextElementSibling : e.currentTarget.previousElementSibling) as HTMLElement; n?.focus() }
    }}
    className={cn('cursor-pointer border-b last:border-0 hover:bg-muted/50 aria-selected:bg-accent/60 focus-visible:outline-offset-[-2px]', className)}>{children}</tr>;
}
export const Td = ({className, ...p}: React.TdHTMLAttributes<HTMLTableCellElement>) => <td {...p} className={cn('px-4 py-3 align-top', className)} />;
export const N = 'text-right tnum whitespace-nowrap';
export const Sub = ({children, mono}: {children: React.ReactNode; mono?: boolean}) =>
  <span className={cn('mt-0.5 block text-xs text-muted-foreground', mono && 'font-mono')}>{children}</span>;
export function Skeleton({rows = 4}: {rows?: number}) {
  return <div className="grid gap-3 py-2" aria-label="불러오는 중">{Array.from({length: rows}, (_, i) => <div key={i} className="skel h-4" style={{width: i % 2 ? '70%' : '100%'}} />)}</div>;
}
export function ErrorLine({error, onRetry}: {error: string; onRetry: () => void}) {
  return <p className="flex flex-wrap items-center gap-2 text-sm text-destructive">읽지 못했습니다: {error}<Button size="sm" onClick={onRetry}>다시 시도</Button></p>;
}
export function Note({children}: {children: React.ReactNode}) { return <p className="text-xs leading-5 text-muted-foreground">{children}</p> }
export function KV({rows}: {rows: [React.ReactNode, React.ReactNode][]}) {
  return <dl className="grid grid-cols-[112px_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-sm">{rows.filter(r => r[1] != null && r[1] !== false).map(([k, v], i) =>
    <React.Fragment key={i}><dt className="text-muted-foreground">{k}</dt><dd className="tnum [overflow-wrap:anywhere]">{v}</dd></React.Fragment>)}</dl>;
}
export function Section({title, children}: {title?: React.ReactNode; children: React.ReactNode}) {
  return <section className="grid gap-2">{title && <h3 className="text-xs font-semibold text-muted-foreground">{title}</h3>}{children}</section>;
}
export const Raw = ({children}: {children: React.ReactNode}) =>
  <pre className="whitespace-pre-wrap rounded-md bg-muted px-3 py-2 font-mono text-xs [overflow-wrap:anywhere]">{children}</pre>;
export function Fold({label, children}: {label: string; children: React.ReactNode}) {
  return <details className="text-sm"><summary className="cursor-pointer w-max font-medium text-primary">{label}</summary><div className="mt-2">{children}</div></details>;
}
export function Meter({value, max, hot}: {value: number; max: number; hot?: boolean}) {
  const w = max ? Math.min(100, (100 * value) / max) : 0;
  return <div className="h-2 overflow-hidden rounded-full bg-muted"><div className={cn('h-full rounded-full', hot ? 'bg-warning' : 'bg-primary')} style={{width: w + '%'}} /></div>;
}
