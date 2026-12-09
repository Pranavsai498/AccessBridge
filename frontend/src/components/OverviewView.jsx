import React from 'react';
import {
  Brain,
  Eye,
  Hand,
  Mic,
  ShieldCheck,
  Zap,
  HelpCircle,
  Sparkles,
  ArrowRight,
  Layers,
  FileCheck2
} from 'lucide-react';
import MetricCard from './MetricCard';
import AccessibilityProfileCard from './AccessibilityProfileCard';

const PRESET_PROFILES = [
  {
    id: 'cognitive_motor',
    name: 'Cognitive + Motor',
    icon: Brain,
    description: 'One question at a time, plain language, minimal precision required, high safety confirmations.',
    features: ['One Step at a Time', 'Plain Language', 'Extra Confirmations', 'Low Precision'],
    profile: {
      visual: 'standard',
      motor: 'limited_mouse_control',
      cognitive: 'simplified_language',
      interaction: 'multimodal',
      confirm_before_submit: true,
      one_field_at_a_time: true,
      high_contrast: false
    }
  },
  {
    id: 'low_vision',
    name: 'Low Vision',
    icon: Eye,
    description: 'Enlarged typography, high-contrast palette, descriptive ARIA labels, and screen-reader ready guidance.',
    features: ['High Contrast (AAA)', 'Large Typography', 'Descriptive ARIA', 'Audio Reader'],
    profile: {
      visual: 'high_contrast',
      motor: 'standard',
      cognitive: 'standard',
      interaction: 'text',
      confirm_before_submit: true,
      one_field_at_a_time: false,
      high_contrast: true
    }
  },
  {
    id: 'motor_assist',
    name: 'Motor Assistance',
    icon: Hand,
    description: 'Generous interactive hitboxes, voice-first input, and keyboard navigation with zero double-click traps.',
    features: ['Large Click Targets', 'Keyboard First', 'Voice Dictation', 'Zero Timing Traps'],
    profile: {
      visual: 'standard',
      motor: 'limited_mouse_control',
      cognitive: 'standard',
      interaction: 'voice',
      confirm_before_submit: true,
      one_field_at_a_time: true,
      high_contrast: false
    }
  },
  {
    id: 'voice_first',
    name: 'Voice-First Assistant',
    icon: Mic,
    description: 'Hands-free conversational completion with spoken field explanations and explicit verbal confirmation.',
    features: ['Hands-Free Voice STT', 'Spoken Guidance TTS', 'Conversational Pace', 'Voice Confirm'],
    profile: {
      visual: 'standard',
      motor: 'tremor_assistance',
      cognitive: 'simplified_language',
      interaction: 'voice',
      confirm_before_submit: true,
      one_field_at_a_time: true,
      high_contrast: false
    }
  }
];

export default function OverviewView({
  activeProfile,
  onSelectProfile,
  safetyDecision,
  pageState,
  onLaunchLiveTask,
  onTryDemo
}) {
  const confidenceScore = safetyDecision ? `${Math.round(safetyDecision.composite_confidence * 100)}%` : '—';
  const riskStatus = safetyDecision ? `Risk: ${safetyDecision.risk_level}` : 'Protected';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
      {/* Hero Section */}
      <section
        className="panel-elevated"
        style={{
          padding: '2rem 2.25rem',
          background: 'linear-gradient(135deg, var(--bg-surface-elevated) 0%, var(--bg-surface) 100%)',
          position: 'relative',
          overflow: 'hidden'
        }}
      >
        <div style={{ position: 'relative', zIndex: 1, maxWidth: '820px' }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', padding: '0.25rem 0.75rem', borderRadius: 'var(--radius-full)', background: 'rgba(16, 185, 129, 0.12)', border: '1px solid rgba(16, 185, 129, 0.3)', marginBottom: '1rem' }}>
            <Sparkles style={{ width: 14, height: 14, color: 'var(--primary)' }} />
            <span style={{ fontSize: '0.75rem', fontWeight: 800, color: 'var(--primary)', letterSpacing: '0.04em', textTransform: 'uppercase' }}>
              Autonomous Agentic Accessibility Layer
            </span>
          </div>

          <h1
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: '2.25rem',
              fontWeight: 900,
              color: 'var(--text-primary)',
              letterSpacing: '-0.03em',
              lineHeight: 1.15,
              marginBottom: '0.75rem'
            }}
          >
            Fill out any web form by talking or typing naturally.
          </h1>

          <p style={{ fontSize: '0.96rem', color: 'var(--text-secondary)', lineHeight: 1.6, marginBottom: '1.35rem', maxWidth: '720px' }}>
            AccessBridge turns confusing websites into one clear question at a time—adapting to how you see, move, and read, and always asking your permission before submitting.
          </p>

          {/* 3-Step Quick Start Strip */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
              gap: '0.65rem',
              marginBottom: '1.4rem'
            }}
          >
            {[
              { n: '1', t: 'Pick your comfort mode', d: 'Choose large text, voice, or step-by-step below.' },
              { n: '2', t: 'Open any web form', d: 'Paste a link or try our built-in demo form.' },
              { n: '3', t: 'Answer & review safely', d: 'Nothing is submitted without your approval.' }
            ].map((s) => (
              <div
                key={s.n}
                style={{
                  padding: '0.65rem 0.85rem',
                  borderRadius: 'var(--radius-sm)',
                  background: 'rgba(0, 0, 0, 0.28)',
                  border: '1px solid var(--border-subtle)',
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: '0.6rem'
                }}
              >
                <span
                  style={{
                    width: '22px',
                    height: '22px',
                    borderRadius: '50%',
                    background: 'rgba(16, 185, 129, 0.18)',
                    color: 'var(--primary)',
                    border: '1px solid rgba(16, 185, 129, 0.35)',
                    fontSize: '0.72rem',
                    fontWeight: 900,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                    marginTop: '1px'
                  }}
                >
                  {s.n}
                </span>
                <div>
                  <div style={{ fontSize: '0.78rem', fontWeight: 800, color: 'var(--text-primary)' }}>{s.t}</div>
                  <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', lineHeight: 1.35 }}>{s.d}</div>
                </div>
              </div>
            ))}
          </div>

          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={onLaunchLiveTask}
              style={{
                padding: '0.8rem 1.45rem',
                borderRadius: 'var(--radius-sm)',
                background: 'var(--primary)',
                color: 'var(--text-inverse)',
                fontWeight: 800,
                fontSize: '0.88rem',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.5rem',
                cursor: 'pointer',
                boxShadow: '0 0 22px var(--primary-glow)'
              }}
            >
              <span>Start Guided Form</span>
              <ArrowRight style={{ width: 16, height: 16 }} />
            </button>

            {onTryDemo && (
              <button
                type="button"
                onClick={onTryDemo}
                style={{
                  padding: '0.8rem 1.25rem',
                  borderRadius: 'var(--radius-sm)',
                  background: 'rgba(255, 255, 255, 0.06)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-muted)',
                  fontWeight: 700,
                  fontSize: '0.85rem',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.45rem',
                  cursor: 'pointer'
                }}
              >
                <Sparkles style={{ width: 15, height: 15, color: 'var(--status-warning)' }} />
                <span>Try Demo Form Now</span>
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Accessibility Profile Selector Section */}
      <section aria-labelledby="a11y_mode_title">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.5rem' }}>
          <div>
            <h2 id="a11y_mode_title" style={{ fontFamily: 'var(--font-display)', fontSize: '1.25rem', fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '-0.01em' }}>
              YOUR ACCESSIBILITY MODE
            </h2>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
              AccessBridge adapts explanation complexity, step pacing, and interaction format to your needs.
            </p>
          </div>
          <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)', fontFamily: 'var(--font-mono)' }}>
            Active Profile: <strong style={{ color: 'var(--primary)' }}>{activeProfile?.name}</strong>
          </span>
        </div>

        <div
          role="radiogroup"
          aria-label="Select Accessibility Interaction Profile"
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
            gap: '0.75rem'
          }}
        >
          {PRESET_PROFILES.map((preset) => (
            <AccessibilityProfileCard
              key={preset.id}
              profile={preset}
              isSelected={activeProfile?.id === preset.id}
              onSelect={onSelectProfile}
              icon={preset.icon}
            />
          ))}
        </div>
      </section>
    </div>
  );
}
