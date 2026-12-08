import { BatteryCharging, BatteryMedium, Clock3, Cpu, HardDrive, MemoryStick, Monitor, type LucideIcon } from 'lucide-react';

import { bridge } from '../../bridge/api';
import { EmptyState, MenuHeader, Meter } from '../../components/layout';
import { usePolling } from '../../hooks/usePolling';
import { formatBytes, formatUptime } from '../../utils/format';
import { StorageSection } from './StorageSection';

const REFRESH_MS = 2000;

export function SystemMenu() {
  const { data: stats, error } = usePolling(() => bridge.getSystemStats(true), REFRESH_MS);

  if (error && !stats) return <EmptyState icon={Monitor} title="Não foi possível ler o sistema" description={error} />;
  if (!stats) return <p className="muted">Lendo informações do sistema...</p>;

  return (
    <div className="system">
      <MenuHeader title="Sistema" subtitle={`${stats.host.name} · ${stats.host.os}`} />

      <div className="system__grid">
        <StatCard icon={Cpu} label="Processador" value={stats.cpu.percent} detail={`${stats.cpu.cores} núcleos lógicos`} />
        <StatCard icon={MemoryStick} label="Memória" value={stats.memory.percent} detail={`${formatBytes(stats.memory.used)} de ${formatBytes(stats.memory.total)}`} />
        <StatCard icon={HardDrive} label="Disco do sistema" value={stats.disk.percent} detail={`${formatBytes(stats.disk.used)} de ${formatBytes(stats.disk.total)}`} />
        {stats.battery ? (
          <StatCard
            icon={stats.battery.plugged ? BatteryCharging : BatteryMedium}
            label="Bateria"
            value={stats.battery.percent}
            detail={stats.battery.plugged ? 'Carregando / na tomada' : 'Usando bateria'}
          />
        ) : (
          <article className="card stat-card">
            <header className="stat-card__header">
              <Clock3 size={16} aria-hidden />
              <span>Ligado há</span>
            </header>
            <p className="stat-card__value">{formatUptime(stats.uptime_seconds)}</p>
          </article>
        )}
      </div>

      <section className="card processes">
        <header className="processes__header">
          <h2>Processos que mais usam memória</h2>
          {stats.battery && <span className="hint">Ligado há {formatUptime(stats.uptime_seconds)}</span>}
        </header>
        {stats.processes.length === 0 && <p className="hint">Coletando a lista de processos...</p>}
        <ul>
          {stats.processes.map((process, index) => (
            <li key={`${process.name}-${index}`}>
              <span>{process.name}</span>
              <span className="muted">{formatBytes(process.memory)}</span>
            </li>
          ))}
        </ul>
      </section>

      <StorageSection />
    </div>
  );
}

function StatCard({ icon: Icon, label, value, detail }: { icon: LucideIcon; label: string; value: number; detail: string }) {
  return (
    <article className="card stat-card">
      <header className="stat-card__header">
        <Icon size={16} aria-hidden />
        <span>{label}</span>
      </header>
      <p className="stat-card__value">{Math.round(value)}%</p>
      <Meter value={value} label={label} />
      <p className="hint">{detail}</p>
    </article>
  );
}
