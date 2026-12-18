import {
  Brain, CalendarClock, CalendarDays, FolderOpen, Gauge, Home, Music2, Palette, Settings2, Sparkles, SquareKanban, StickyNote, type LucideIcon,
} from 'lucide-react';

export type MenuId = 'home' | 'chat' | 'agenda' | 'tasks' | 'routines' | 'memory' | 'music' | 'files' | 'notes' | 'system' | 'profile' | 'settings';

export interface MenuDefinition {
  id: MenuId;
  label: string;
  description: string;
  icon: LucideIcon;
}

export const MENUS: MenuDefinition[] = [
  { id: 'home', label: 'Início', description: 'Seu resumo do momento', icon: Home },
  { id: 'chat', label: 'Assistente', description: 'Converse com a KIRA', icon: Sparkles },
  { id: 'agenda', label: 'Agenda', description: 'Compromissos, rotinas e prazos', icon: CalendarDays },
  { id: 'tasks', label: 'Tarefas', description: 'Quadro de tarefas', icon: SquareKanban },
  { id: 'routines', label: 'Rotinas', description: 'Rotinas e agendamentos', icon: CalendarClock },
  { id: 'memory', label: 'Memória', description: 'O que a KIRA sabe de você', icon: Brain },
  { id: 'music', label: 'Músicas', description: 'Sua biblioteca local', icon: Music2 },
  { id: 'files', label: 'Arquivos', description: 'Navegue pelas suas pastas', icon: FolderOpen },
  { id: 'notes', label: 'Notas', description: 'Anotações rápidas', icon: StickyNote },
  { id: 'system', label: 'Sistema', description: 'Desempenho do PC', icon: Gauge },
  { id: 'profile', label: 'Personalização', description: 'Seu perfil e aparência', icon: Palette },
  { id: 'settings', label: 'Configurações', description: 'Comportamento e Claude', icon: Settings2 },
];

export const menuById = (id: MenuId) => MENUS.find((menu) => menu.id === id) ?? MENUS[0];
