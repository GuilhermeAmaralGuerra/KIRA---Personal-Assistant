import { Check } from 'lucide-react';
import { useEffect, useState } from 'react';

import type { CollapsedDisplay, Theme } from '../../bridge/types';
import { Segmented, Toggle } from '../../components/controls';
import { Kira } from '../../components/Kira';
import { MenuHeader, Section, SettingRow } from '../../components/layout';
import { useSettings } from '../../state/SettingsProvider';

const ACCENTS = ['#7c5cff', '#4f8cff', '#14b8a6', '#22c55e', '#f59e0b', '#f43f5e', '#ec4899', '#e5e5e5'];
const THEMES: { value: Theme; label: string }[] = [
  { value: 'dark', label: 'Escuro' },
  { value: 'graphite', label: 'Grafite' },
  { value: 'light', label: 'Claro' },
];
const COLLAPSED: { value: CollapsedDisplay; label: string }[] = [
  { value: 'clock', label: 'Relógio' },
  { value: 'greeting', label: 'Saudação' },
  { value: 'music', label: 'Música' },
];

/** Perfil e aparência do usuário (salvo em data/settings.json). */
export function ProfileMenu() {
  const { settings, app, update } = useSettings();
  const { user } = settings;
  const [name, setName] = useState(user.name);

  useEffect(() => setName(user.name), [user.name]);

  const saveName = () => name.trim() !== user.name && void update({ user: { name } });

  return (
    <div className="profile">
      <MenuHeader title="Personalização" subtitle="Deixe a KIRA com a sua cara." />

      <Section title="Perfil">
        <div className="profile__identity card">
          <Kira size={72} animated greet="blep" />
          <label className="field">
            <span className="field__label">Como a {app.assistant_name} deve te chamar?</span>
            <input
              className="input"
              value={name}
              maxLength={40}
              placeholder="Seu nome"
              onChange={(e) => setName(e.target.value)}
              onBlur={saveName}
              onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
            />
          </label>
        </div>
      </Section>

      <Section title="Aparência">
        <SettingRow label="Tema">
          <Segmented label="Tema" value={user.theme} options={THEMES} onChange={(theme) => void update({ user: { theme } })} />
        </SettingRow>
        <SettingRow label="Cor de destaque" description="Usada em botões, ícones ativos e no player.">
          <div className="swatches" role="radiogroup" aria-label="Cor de destaque">
            {ACCENTS.map((color) => (
              <button
                key={color}
                type="button"
                role="radio"
                aria-checked={user.accent === color}
                aria-label={color}
                className="swatch"
                style={{ background: color }}
                onClick={() => void update({ user: { accent: color } })}
              >
                {user.accent === color && <Check size={13} aria-hidden />}
              </button>
            ))}
            <label className="swatch swatch--custom" title="Cor personalizada">
              <input type="color" value={user.accent} aria-label="Cor personalizada" onChange={(e) => void update({ user: { accent: e.target.value } })} />
            </label>
          </div>
        </SettingRow>
      </Section>

      <Section title="KIRA recolhida">
        <SettingRow label="O que mostrar na pílula" description="“Música” mostra a faixa atual quando algo estiver tocando.">
          <Segmented
            label="Conteúdo da pílula"
            value={user.collapsed_display}
            options={COLLAPSED}
            onChange={(collapsed_display) => void update({ user: { collapsed_display } })}
          />
        </SettingRow>
        <SettingRow label="Mostrar segundos no relógio">
          <Toggle label="Mostrar segundos" checked={user.show_seconds} onChange={(show_seconds) => void update({ user: { show_seconds } })} />
        </SettingRow>
      </Section>
    </div>
  );
}
