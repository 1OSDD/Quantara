import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  BookOpenText,
  CandlestickChart,
  Database,
  FlaskConical,
  Bot,
  Network,
  ScanSearch,
  Settings,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import type { ComponentType } from 'react'
import { AllocationIcon, CompassChatIcon, PorticoIcon, type NavIconProps } from '@/components/brand/nav-icons'
import { isLabUser } from '@/lib/access'
import { sessionQuery } from '@/lib/queries'

export interface NavItem {
  to: string
  label: string
  icon: ComponentType<NavIconProps>
  description: string
  keywords?: string[]
}

/** Investor experience: plain language, no infrastructure (UI_UX_SPEC §3, ADR-028). */
export const INVESTOR_NAV: NavItem[] = [
  { to: '/', label: 'Home', icon: PorticoIcon, description: 'Your portfolios and what needs attention' },
  {
    to: '/markets',
    label: 'Markets',
    icon: CandlestickChart,
    description: 'Look up stocks, funds and crypto',
    keywords: ['explorer', 'search', 'watchlist', 'prices'],
  },
  {
    to: '/portfolios',
    label: 'Portfolios',
    icon: AllocationIcon,
    description: 'Build and review your portfolios',
    keywords: ['holdings', 'risk'],
  },
  {
    to: '/advisor',
    label: 'Advisor',
    icon: CompassChatIcon,
    description: 'Ask questions about your portfolios',
    keywords: ['assistant', 'chat', 'ai'],
  },
  {
    to: '/profile',
    label: 'Profile',
    icon: UserRound,
    description: 'Your investor profile',
    keywords: ['risk tolerance', 'questionnaire'],
  },
]

/** Technical and academic area; shown only to knowledge engineers, auditors and admins. */
export const LAB_NAV: NavItem[] = [
  {
    to: '/agents',
    label: 'Agents',
    icon: Bot,
    description: 'Architecture, PEAS, coordination and the learning element',
    keywords: ['peas', 'orchestrator', 'blackboard', 'monitoring', 'learning'],
  },
  {
    to: '/inspector',
    label: 'Inspector',
    icon: ScanSearch,
    description: 'Inference traces, rule firings and explanations',
    keywords: ['trace', 'rules', 'why not'],
  },
  {
    to: '/knowledge',
    label: 'Knowledge Base',
    icon: BookOpenText,
    description: 'Rule bases and policies',
    keywords: ['rules', 'policies', 'kb'],
  },
  {
    to: '/csp',
    label: 'CSP Explorer',
    icon: Network,
    description: 'Constraint search algorithms, counters and search trees',
    keywords: ['csp', 'backtracking', 'forward checking', 'arc consistency', 'queens'],
  },
  {
    to: '/governance',
    label: 'Governance',
    icon: ShieldCheck,
    description: 'Decision records and audit log',
    keywords: ['audit', 'hash chain', 'records'],
  },
  {
    to: '/evaluation',
    label: 'Evaluation',
    icon: FlaskConical,
    description: 'Experiment results and their deviations',
    keywords: ['experiments', 'walk-forward', 'csp comparison', 'look-ahead'],
  },
  {
    to: '/data-sources',
    label: 'Data Sources',
    icon: Database,
    description: 'Providers, ingestion and licences',
    keywords: ['providers', 'alpaca', 'tiingo', 'fred', 'ingestion'],
  },
  {
    to: '/system',
    label: 'System',
    icon: Activity,
    description: 'Service health and diagnostics',
    keywords: ['health', 'database', 'status'],
  },
]

export const SETTINGS_NAV: NavItem = {
  to: '/settings',
  label: 'Settings',
  icon: Settings,
  description: 'Appearance and account',
  keywords: ['theme', 'dark', 'light', 'account'],
}

/** Navigation visible to the signed-in user. */
export function useNav(): { investor: NavItem[]; lab: NavItem[]; all: NavItem[] } {
  const { data: session } = useQuery(sessionQuery)
  const lab = isLabUser(session) ? LAB_NAV : []
  return { investor: INVESTOR_NAV, lab, all: [...INVESTOR_NAV, ...lab, SETTINGS_NAV] }
}

export function isActivePath(pathname: string, to: string): boolean {
  return to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(`${to}/`)
}
