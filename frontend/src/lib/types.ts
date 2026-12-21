// TypeScript mirror of the Python models (src/blueprint/spec/models.py and the engine).

export type ValueType = 'number' | 'boolean' | 'string';
export type Value = number | boolean | string;
export type Severity = 'error' | 'warning' | 'info';

export interface State {
  id: string;
  name?: string | null;
  description?: string;
  terminal?: boolean;
}

export interface Event {
  id: string;
  description?: string;
}

export interface Actor {
  id: string;
  name?: string | null;
  description?: string;
}

export interface Variable {
  id: string;
  type: ValueType;
  default?: Value | null;
  description?: string;
}

export interface Transition {
  id: string;
  source: string;
  target: string;
  event: string;
  actor?: string | null;
  guard?: string | null;
  description?: string;
}

export interface Rule {
  id: string;
  condition: string;
  states?: string[];
  description?: string;
}

export interface Position {
  x: number;
  y: number;
}

export interface WorkflowSpec {
  id: string;
  name: string;
  version?: string;
  description?: string;
  initial_state: string;
  states: State[];
  events: Event[];
  transitions: Transition[];
  actors: Actor[];
  variables: Variable[];
  rules: Rule[];
  layout?: Record<string, Position>;
}

export interface Issue {
  code: string;
  severity: Severity;
  message: string;
  path: string;
  element: string | null;
  hint: string;
}

export interface ValidationReport {
  valid: boolean;
  errors: number;
  warnings: number;
  infos: number;
  issues: Issue[];
}

export interface SpecSummary {
  id: string;
  name: string;
  description: string;
  states: number;
  transitions: number;
  valid: boolean;
  errors: number;
  warnings: number;
  readable: boolean;
  updated_at?: string | null;
  preview?: Preview | null;
}

/** A thumbnail sketch of a workflow: positions in the unit square. */
export interface Preview {
  nodes: { x: number; y: number; initial: boolean; terminal: boolean }[];
  edges: [number, number][];
}

export interface TemplateSummary {
  id: string;
  name: string;
  description: string;
  category: string;
  states: number;
  transitions: number;
  actors: string[];
  preview: Preview;
}

export interface Step {
  event: string;
  data?: Record<string, Value>;
  actor?: string | null;
}

export interface StepResult {
  index: number;
  event: string;
  source: string;
  target: string | null;
  transition: string | null;
  accepted: boolean;
  reason: string;
  context: Record<string, Value>;
  violations: RuleViolation[];
}

export interface RuleViolation {
  rule: string;
  state: string;
  message: string;
}

export interface AvailableEvent {
  event: string;
  transition: string;
  target: string;
  actor: string | null;
  guard: string | null;
  enabled: boolean;
}

export interface SimulationResult {
  status: 'completed' | 'rejected' | 'invalid';
  message: string;
  initial_state: string;
  final_state: string;
  finished: boolean;
  context: Record<string, Value>;
  steps: StepResult[];
  violations: RuleViolation[];
  available: AvailableEvent[];
  issues: Issue[];
}

export interface ScenarioStep {
  event: string;
  transition: string;
  source: string;
  target: string;
  actor: string | null;
  guard: string | null;
}

export interface Scenario {
  name: string;
  steps: ScenarioStep[];
  final_state: string;
  finished: boolean;
}

export interface ScenarioSuite {
  scenarios: Scenario[];
  covered: number;
  total: number;
  uncovered: string[];
}

export interface CollectionDiff {
  added: string[];
  removed: string[];
  changed: string[];
}

export interface Attempt {
  number: number;
  errors: number;
  warnings: number;
}

export interface GenerationResult {
  spec: WorkflowSpec | null;
  report: ValidationReport;
  attempts: Attempt[];
  diff_summary: string;
  model: string;
}

export interface AssistantStatus {
  enabled: boolean;
  model: string | null;
}

/** One line of the streamed assistant response. */
export type Progress =
  | { type: 'drafting'; attempt: number; max_attempts: number }
  | { type: 'checked'; attempt: number; max_attempts: number; errors: number; warnings: number }
  | { type: 'result'; result: GenerationResult }
  | { type: 'error'; detail: string };

// Hosted mode: accounts and organisations.
export interface Org {
  id: string;
  name: string;
  personal: boolean;
  plan: 'free' | 'team' | 'enterprise';
  role: 'owner' | 'admin' | 'member';
  subscription_status?: string | null;
}

export interface Me {
  id: string;
  email: string;
  orgs: Org[];
}

export interface Member {
  user_id: string;
  email: string;
  role: Org['role'];
  created_at: string;
}

export interface Invitation {
  token: string;
  email: string;
  role: 'admin' | 'member';
  created_at: string;
  url: string;
}

export interface Team {
  org: Org;
  members: Member[];
  invitations: Invitation[];
}
