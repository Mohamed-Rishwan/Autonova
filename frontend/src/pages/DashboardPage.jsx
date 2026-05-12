import { useEffect, useState, useCallback, useRef } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, RefreshCw, XCircle, Zap, Folder, FileText, Clock, ShieldAlert, CheckCircle2, XCircle as XIcon, Download, FileDown, Brain, GitBranch, AlertTriangle, X } from 'lucide-react'
import StatusBadge from '../components/StatusBadge'
import {
  getStatus, getMetrics, getLogs, getSummary, getSecurity, getReadiness,
  recheckJob, cancelJob, downloadProject, downloadReport,
  getFunctions, getMismatches, runMlAudit,
} from '../services/api'

// Terminal states where polling can stop
const TERMINAL = new Set(['completed', 'failed', 'cancelled'])

// Stages that are still in-progress (show spinner)
const ACTIVE = new Set([
  'pending', 'uploaded', 'analyzing',
  'intent_generated', 'behavior_analyzed', 'logic_analyzed',
  'test_generated', 'test_executed', 'improving',
  'security_analysis', 'readiness_check', 'generating_docs',
  'reporting', 'packaging',
])

function MetricCard({ label, value, unit = '', color = 'indigo' }) {
  const colors = {
    indigo: 'border-indigo-700 bg-indigo-950/40',
    green:  'border-green-700 bg-green-950/40',
    red:    'border-red-700 bg-red-950/40',
    yellow: 'border-yellow-700 bg-yellow-950/40',
    purple: 'border-purple-700 bg-purple-950/40',
    cyan:   'border-cyan-700 bg-cyan-950/40',
  }
  return (
    <div className={`rounded-xl border p-4 ${colors[color] ?? colors.indigo}`}>
      <p className="text-xs text-gray-400 uppercase tracking-wider mb-1">{label}</p>
      <p className="text-2xl font-bold text-white">
        {value ?? '—'}<span className="text-sm font-normal text-gray-400 ml-1">{unit}</span>
      </p>
    </div>
  )
}

const RISK_STYLE = {
  critical: 'bg-red-900 text-red-300 border border-red-700',
  high:     'bg-orange-900 text-orange-300 border border-orange-700',
  medium:   'bg-yellow-900 text-yellow-300 border border-yellow-700',
  low:      'bg-blue-900 text-blue-300 border border-blue-700',
  safe:     'bg-green-900 text-green-300 border border-green-700',
  unknown:  'bg-gray-800 text-gray-400 border border-gray-700',
}

const SEVERITY_STYLE = {
  critical: 'bg-red-900/70 text-red-300',
  high:     'bg-orange-900/70 text-orange-300',
  medium:   'bg-yellow-900/70 text-yellow-300',
  low:      'bg-blue-900/70 text-blue-300',
}

function SecurityPanel({ security }) {
  if (!security?.available) return null
  const riskKey = security.overall_risk?.toLowerCase() ?? 'unknown'
  const totalDetected = security.total_detected ?? security.issue_count ?? 0
  const fixedCount = security.fixed_count ?? 0
  const unfixedCount = security.unfixed_count ?? totalDetected

  return (
    <div className="bg-gray-900 border border-gray-700 rounded-xl p-4 mb-6">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <ShieldAlert size={14} className="text-yellow-400" />
          <p className="text-xs text-gray-500 uppercase tracking-wider">
            Security Analysis
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-gray-500">{security.scanned_files} files scanned</span>
          <span className={`text-xs font-semibold px-2.5 py-0.5 rounded-full uppercase ${RISK_STYLE[riskKey] ?? RISK_STYLE.unknown}`}>
            {security.overall_risk}
          </span>
        </div>
      </div>

      {/* Fix summary bar */}
      {totalDetected > 0 && (
        <div className="flex items-center gap-4 mb-3 px-3 py-2 bg-gray-800/60 rounded-lg text-xs">
          <span className="text-gray-400">Detected: <span className="text-white font-bold">{totalDetected}</span></span>
          <span className="text-green-400">Fixed: <span className="font-bold">{fixedCount}</span></span>
          <span className="text-red-400">Remaining: <span className="font-bold">{unfixedCount}</span></span>
        </div>
      )}

      {security.summary && (
        <p className="text-sm text-gray-300 mb-4 leading-relaxed">{security.summary}</p>
      )}

      {security.issues?.length === 0 ? (
        <p className="text-green-400 text-sm">No security issues detected.</p>
      ) : (
        <div className="space-y-3">
          {security.issues.map((issue, i) => {
            const sevKey = issue.severity?.toLowerCase() ?? 'low'
            const isFixed = issue.fixed === true
            return (
              <details key={i} className={`border rounded-lg ${isFixed ? 'border-green-900/60' : 'border-gray-800'}`}>
                <summary className="flex items-center gap-3 px-3 py-2.5 cursor-pointer hover:bg-gray-800/50 transition-colors select-none">
                  <span className={`text-xs font-bold px-2 py-0.5 rounded uppercase ${SEVERITY_STYLE[sevKey] ?? SEVERITY_STYLE.low}`}>
                    {issue.severity}
                  </span>
                  <span className="text-xs text-gray-400 font-mono px-1.5 py-0.5 bg-gray-800 rounded">
                    {issue.category}
                  </span>
                  <span className="text-sm text-white flex-1 truncate">{issue.title}</span>
                  {/* Status badge */}
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded-full shrink-0 ${
                    isFixed
                      ? 'bg-green-900/70 text-green-300 border border-green-700'
                      : 'bg-red-900/70 text-red-300 border border-red-700'
                  }`}>
                    {isFixed ? 'fixed' : 'not fixed'}
                  </span>
                </summary>
                <div className="px-3 pb-3 space-y-2 text-xs">
                  {issue.affected_files?.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-1">
                      <span className="text-gray-500 font-semibold mr-1">File with security issues:</span>
                      {issue.affected_files.map((f, fi) => (
                        <span key={fi} className="font-mono px-1.5 py-0.5 bg-gray-800 text-gray-400 rounded">{f}</span>
                      ))}
                    </div>
                  )}
                  {issue.explanation && (
                    <div className="mt-2 text-gray-300">
                      <span className="text-gray-500 font-semibold block mb-0.5">What is the security issue:</span>
                      <p className="leading-relaxed">{issue.explanation}</p>
                    </div>
                  )}
                  {isFixed ? (
                    <div className="mt-2 p-2 bg-green-950/30 border border-green-900/50 rounded">
                      <p className="text-green-400 text-xs font-semibold mb-0.5">What changes we do it for fixing security issues</p>
                      <p className="text-green-300 leading-relaxed whitespace-pre-wrap">
                        {issue.fix_applied || 'Auto-fix applied successfully.'}
                      </p>
                    </div>
                  ) : (
                    <div className="mt-2 p-2 bg-red-950/20 border border-red-900/40 rounded">
                      <p className="text-red-400 text-xs font-semibold mb-0.5">Fix Status</p>
                      <p className="text-red-300 leading-relaxed">
                        {issue.fix_applied || 'Could not be auto-fixed. Manual remediation required.'}
                      </p>
                    </div>
                  )}
                  {issue.fix_explanation && (
                    <div className="mt-2 p-2 bg-blue-950/30 border border-blue-900/50 rounded">
                      <p className="text-blue-400 text-xs font-semibold mb-0.5">Explain how do fixing that security issues</p>
                      <p className="text-blue-300 leading-relaxed whitespace-pre-wrap">{issue.fix_explanation}</p>
                    </div>
                  )}
                </div>
              </details>
            )
          })}
        </div>
      )}
    </div>
  )
}

const VERDICT_STYLE = {
  ready:       'bg-green-900 text-green-300 border border-green-700',
  conditional: 'bg-yellow-900 text-yellow-300 border border-yellow-700',
  not_ready:   'bg-red-900 text-red-300 border border-red-700',
  unknown:     'bg-gray-800 text-gray-400 border border-gray-700',
}

function ReadinessPanel({ readiness }) {
  if (!readiness?.available) return null
  const vk = readiness.verdict ?? 'unknown'
  const score = readiness.overall_score ?? 0

  return (
    <div className="bg-gray-900 border border-gray-700 rounded-xl p-4 mb-6">
      <div className="flex items-center justify-between mb-4">
        <p className="text-xs text-gray-500 uppercase tracking-wider">Deployment Readiness</p>
        <div className="flex items-center gap-3">
          <span className="text-2xl font-bold text-white">{score.toFixed(1)}<span className="text-sm font-normal text-gray-400">%</span></span>
          <span className={`text-xs font-semibold px-2.5 py-1 rounded-full uppercase ${VERDICT_STYLE[vk] ?? VERDICT_STYLE.unknown}`}>
            {vk.replace('_', ' ')}
          </span>
        </div>
      </div>

      {readiness.summary && (
        <p className="text-sm text-gray-300 mb-4 leading-relaxed">{readiness.summary}</p>
      )}

      <div className="space-y-2">
        {readiness.checks?.map((check, i) => (
          <div key={i} className="flex items-start gap-3 py-2 border-b border-gray-800 last:border-0">
            <div className="mt-0.5 shrink-0">
              {check.passed
                ? <CheckCircle2 size={14} className="text-green-400" />
                : <XIcon size={14} className="text-red-400" />
              }
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm text-white font-medium">{check.name}</span>
                <span className="text-xs text-gray-500 shrink-0">{check.weight}% weight</span>
              </div>
              {/* Score bar */}
              <div className="mt-1 h-1.5 bg-gray-800 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all ${
                    check.score >= 75 ? 'bg-green-500' :
                    check.score >= 50 ? 'bg-yellow-500' : 'bg-red-500'
                  }`}
                  style={{ width: `${check.score}%` }}
                />
              </div>
              <p className="mt-1 text-xs text-gray-400">{check.detail}</p>
            </div>
            <span className="text-xs font-mono text-gray-500 shrink-0 mt-0.5">{check.score.toFixed(0)}/100</span>
          </div>
        ))}
      </div>
    </div>
  )
}

const MISMATCH_SEVERITY = {
  critical: 'text-red-400 bg-red-900/30 border-red-800',
  high:     'text-orange-400 bg-orange-900/30 border-orange-800',
  medium:   'text-yellow-400 bg-yellow-900/30 border-yellow-800',
  low:      'text-blue-400 bg-blue-900/30 border-blue-800',
}

function FunctionIntelligencePanel({ functions, mismatches, metrics, isActive }) {
  const fnCount = metrics?.functions_detected ?? 0
  const intentCount = metrics?.intent_count ?? 0
  const behaviorCount = metrics?.behavior_count ?? 0
  const mismatchCount = metrics?.mismatch_count ?? 0
  const fnTestCount = metrics?.functions_tested ?? 0

  // Always render the panel once metrics are available
  if (!metrics) return null

  const mismatchList = mismatches?.comparisons ?? []

  return (
    <div className="bg-gray-900 border border-indigo-800/60 rounded-xl p-4 mb-6">
      <div className="flex items-center gap-2 mb-4">
        <Brain size={14} className="text-indigo-400" />
        <p className="text-xs text-gray-400 uppercase tracking-wider">Function Intelligence</p>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mb-4">
        {[
          { label: 'Functions', value: fnCount, color: 'text-indigo-300' },
          { label: 'Intents', value: intentCount, color: 'text-purple-300' },
          { label: 'Behaviors', value: behaviorCount, color: 'text-cyan-300' },
          { label: 'Mismatches', value: mismatchCount, color: mismatchCount > 0 ? 'text-yellow-300' : 'text-green-300' },
          { label: 'Test Fns', value: fnTestCount, color: 'text-green-300' },
        ].map(({ label, value, color }) => (
          <div key={label} className="bg-gray-800/60 rounded-lg p-2.5 text-center">
            <p className={`text-lg font-bold ${color}`}>{value}</p>
            <p className="text-xs text-gray-500 mt-0.5">{label}</p>
          </div>
        ))}
      </div>

      {/* Intent vs Behavior Mismatches — always visible */}
      <div>
        <div className="flex items-center gap-2 mb-2">
          <AlertTriangle size={12} className="text-yellow-400" />
          <p className="text-xs text-gray-500">Intent vs Behavior Mismatches</p>
        </div>
        {mismatchList.length > 0 ? (
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {mismatchList.slice(0, 20).map((c, i) => {
              const sevKey = c.severity?.toLowerCase() ?? 'low'
              return (
                <details key={i} className={`border rounded-lg text-xs ${MISMATCH_SEVERITY[sevKey] ?? MISMATCH_SEVERITY.low}`}>
                  <summary className="flex items-center gap-2 px-3 py-2 cursor-pointer hover:opacity-80 select-none">
                    <span className="font-bold uppercase text-[10px]">{c.severity}</span>
                    <span className="font-mono text-gray-300 flex-1 truncate">{c.function_id?.split('::')[1] ?? c.function_id}</span>
                    <span className="text-gray-500 shrink-0">{c.mismatch_type}</span>
                  </summary>
                  <div className="px-3 pb-3 space-y-1.5">
                    <p className="text-gray-300">{c.explanation || c.mismatch_description}</p>
                    {c.suggested_fix && (
                      <p className="text-green-400 italic">{c.suggested_fix}</p>
                    )}
                  </div>
                </details>
              )
            })}
          </div>
        ) : (
          <p className="text-gray-600 text-sm italic">
            {isActive ? 'Comparison analysis in progress…' : 'No mismatches detected'}
          </p>
        )}
      </div>

      {/* Function list (collapsible) */}
      {functions?.functions?.length > 0 && (
        <details className="mt-4">
          <summary className="text-xs text-gray-500 cursor-pointer hover:text-gray-300 select-none">
            View extracted functions ({functions.total})
          </summary>
          <div className="mt-2 max-h-48 overflow-y-auto space-y-1">
            {functions.functions.slice(0, 50).map((fn, i) => (
              <div key={i} className="flex items-center gap-2 text-xs px-2 py-1 bg-gray-800/40 rounded">
                <span className="text-indigo-400 font-mono shrink-0">{fn.language}</span>
                <GitBranch size={10} className="text-gray-600 shrink-0" />
                <span className="text-gray-300 font-mono">{fn.name}</span>
                {fn.class_name && (
                  <span className="text-gray-600">in {fn.class_name}</span>
                )}
                <span className="text-gray-600 ml-auto shrink-0">{fn.file_path}</span>
              </div>
            ))}
            {functions.total > 50 && (
              <p className="text-xs text-gray-600 px-2">...and {functions.total - 50} more</p>
            )}
          </div>
        </details>
      )}
    </div>
  )
}

function LogLine({ line }) {
  const isError = line.includes('[ERROR]')
  const isSuccess = line.includes('complete') || line.includes('ready') || line.includes('success')
  const cls = isError ? 'text-red-400' : isSuccess ? 'text-green-400' : 'text-gray-300'
  return <div className={`leading-5 ${cls}`}>{line}</div>
}

export default function DashboardPage() {
  const { id } = useParams()
  const [status, setStatus] = useState(null)
  const [metrics, setMetrics] = useState(null)
  const [logs, setLogs] = useState([])
  const [summary, setSummary] = useState(null)
  const [security, setSecurity] = useState(null)
  const [readiness, setReadiness] = useState(null)
  const [functions, setFunctions] = useState(null)
  const [mismatches, setMismatches] = useState(null)
  const [error, setError] = useState(null)
  const [actionMsg, setActionMsg] = useState(null)
  const [logsLimit, setLogsLimit] = useState(100)
  const [logsExpanded, setLogsExpanded] = useState(false)

  const [auditing, setAuditing] = useState(false)
  const [auditResult, setAuditResult] = useState(null)

  const logsEndRef = useRef(null)

  const fetchAll = useCallback(async () => {
    // Use allSettled so one failing endpoint doesn't kill the rest
    const [s, m, l, sm, sec, rdy, fns, mm] = await Promise.allSettled([
      getStatus(id),
      getMetrics(id),
      getLogs(id),
      getSummary(id),
      getSecurity(id),
      getReadiness(id),
      getFunctions(id),
      getMismatches(id),
    ])

    if (s.status === 'rejected') {
      const err = s.reason
      if (!err.response) {
        // No response at all — backend is not reachable
        setError('Cannot connect to backend. Make sure the server is running on http://localhost:8000')
      } else if (err.response.status === 404) {
        // Job was lost (backend restarted — in-memory store was cleared)
        setError('Job not found. The backend was restarted and lost this job. Please upload your project again.')
      } else {
        setError(err.response?.data?.detail || `Server error (${err.response.status}). Check the backend logs.`)
      }
      return
    }

    setError(null)
    setStatus(s.value.data)
    if (m.status === 'fulfilled') setMetrics(m.value.data)
    if (l.status === 'fulfilled') setLogs(l.value.data.logs || [])
    if (sm.status === 'fulfilled') setSummary(sm.value.data)
    if (sec.status === 'fulfilled') setSecurity(sec.value.data)
    if (rdy.status === 'fulfilled') setReadiness(rdy.value.data)
    if (fns.status === 'fulfilled') setFunctions(fns.value.data)
    if (mm.status === 'fulfilled') setMismatches(mm.value.data)
  }, [id])

  // Auto-scroll logs
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs])

  // Polling: every 3s while active, stop when terminal or job not found
  useEffect(() => {
    fetchAll()
    const interval = setInterval(() => {
      if (status && TERMINAL.has(status.status)) { clearInterval(interval); return }
      if (error && error.includes('not found')) { clearInterval(interval); return }
      fetchAll()
    }, 3000)
    return () => clearInterval(interval)
  }, [fetchAll, status?.status, error])

  const handleRecheck = async () => {
    try {
      await recheckJob(id)
      setActionMsg('Recheck started — improvement loop is running again. Check logs for progress.')
      await fetchAll()
    } catch (err) {
      setActionMsg(err.response?.data?.detail || 'Failed to start recheck.')
    }
  }

  const handleRunAudit = async () => {
    setAuditing(true)
    try {
      const res = await runMlAudit(id)
      if (res.data && res.data.status === 'ok') {
        const formatted = res.data.metrics.map(r => {
           let p = String(r.Prediction);
           if (r.Model === 'Refactoring') {
             p = (p.toLowerCase() === 'yes' || p === '1') ? 'Required' : 'Safe';
           } else if (r.Model === 'Quality_Score') {
             if (p === '0') p = 'Low Quality';
             else if (p === '1') p = 'Medium Quality';
             else if (p === '2') p = 'High Quality';
           } else {
             if (p === '0') p = 'Low Risk';
             if (p === '1') p = 'High Risk';
           }
           
           return {
             ...r,
             Model: r.Model.replace(/_/g, ' '),
             PredictionLabel: p
           }
        });
        setAuditResult(formatted)
      } else {
        setActionMsg("ML Audit error: " + (res.data?.message || "Internal server error"))
      }
    } catch (err) {
      setActionMsg("Failed to connect to ML Audit endpoint: " + err.message)
    } finally {
      setAuditing(false)
    }
  }

  const handleCancel = async () => {
    try {
      await cancelJob(id)
      await fetchAll()
    } catch (err) {
      setActionMsg(err.response?.data?.detail || 'Failed to cancel job.')
    }
  }

  const isActive = status && ACTIVE.has(status.status)

  return (
    <div className="min-h-screen px-4 py-8 max-w-5xl mx-auto">
      {/* Top bar */}
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-3">
          <Link to="/" className="text-gray-400 hover:text-white transition-colors">
            <ArrowLeft size={20} />
          </Link>
          <div className="flex items-center gap-2">
            <Zap size={20} className="text-indigo-400" />
            <span className="font-bold text-lg">AUTO<span className="text-indigo-400">NOVA</span></span>
          </div>
        </div>
        <button
          onClick={fetchAll}
          className="flex items-center gap-2 text-sm text-gray-400 hover:text-white transition-colors"
        >
          <RefreshCw size={16} className={isActive ? 'animate-spin' : ''} />
          {isActive ? 'Running…' : 'Refresh'}
        </button>
      </div>

      {error && (
        <div className="mb-6 px-4 py-3 bg-red-900/40 border border-red-700 rounded-lg text-red-300 text-sm">
          {error}
        </div>
      )}
      {actionMsg && (
        <div className="mb-4 px-4 py-3 bg-indigo-900/40 border border-indigo-700 rounded-lg text-indigo-300 text-sm flex justify-between">
          {actionMsg}
          <button onClick={() => setActionMsg(null)} className="text-indigo-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Job header */}
      <div className="bg-gray-900 border border-gray-700 rounded-xl p-6 mb-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex-1 min-w-0">
            <p className="text-xs text-gray-500 mb-1">Job ID</p>
            <p className="font-mono text-sm text-gray-300 break-all">{id}</p>
            {status && (
              <div className="mt-3 flex flex-wrap gap-3 items-center">
                <StatusBadge status={status.status} />
                <span className="text-gray-500 text-xs capitalize">{status.input_type}</span>
                <span className="text-gray-600 text-xs truncate max-w-xs">{status.input_name}</span>
                {status.elapsed_seconds != null && (
                  <span className="flex items-center gap-1 text-gray-600 text-xs">
                    <Clock size={11} />
                    {status.elapsed_seconds}s
                  </span>
                )}
              </div>
            )}
            {status?.error_message && (
              <p className="mt-2 text-red-400 text-xs">{status.error_message}</p>
            )}
          </div>
          <div className="flex gap-2">
            <button
              onClick={handleRunAudit}
              disabled={auditing}
              className="flex items-center gap-1.5 px-3 py-2 bg-purple-700 hover:bg-purple-600 text-white text-sm rounded-lg transition-colors disabled:opacity-50"
            >
              <Brain size={14} /> {auditing ? 'Auditing...' : 'Run Deterministic ML Audit'}
            </button>
            {status?.status === 'completed' && (
              <button
                onClick={handleRecheck}
                className="flex items-center gap-1.5 px-3 py-2 bg-indigo-700 hover:bg-indigo-600 text-white text-sm rounded-lg transition-colors"
              >
                <RefreshCw size={14} /> Recheck Improved Project
              </button>
            )}
            {!TERMINAL.has(status?.status) && (
              <button
                onClick={handleCancel}
                className="flex items-center gap-1.5 px-3 py-2 bg-gray-700 hover:bg-red-700 text-white text-sm rounded-lg transition-colors"
              >
                <XCircle size={14} /> Cancel
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Completion banner */}
      {status?.status === 'completed' && (
        <div className="bg-green-950/40 border border-green-700 rounded-xl p-5 mb-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <CheckCircle2 size={22} className="text-green-400 shrink-0" />
              <div>
                <p className="font-semibold text-green-300">Analysis Complete</p>
                <p className="text-xs text-green-500 mt-0.5">
                  Improved project, test results, security findings, and readiness report are ready.
                </p>
              </div>
            </div>
            <div className="flex gap-2 flex-wrap">
              <button
                onClick={() => downloadProject(id)}
                className="flex items-center gap-1.5 px-4 py-2 bg-green-700 hover:bg-green-600 text-white text-sm rounded-lg transition-colors font-medium"
              >
                <Download size={14} /> Download Project
              </button>
              <button
                onClick={() => downloadReport(id)}
                className="flex items-center gap-1.5 px-4 py-2 bg-indigo-700 hover:bg-indigo-600 text-white text-sm rounded-lg transition-colors font-medium"
              >
                <FileDown size={14} /> Download PDF Report
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Metrics grid */}
      {metrics && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4 mb-6">
          <MetricCard label="Code Coverage"    value={metrics.code_coverage?.toFixed(1)}          unit="%" color="green" />
          <MetricCard label="Pass Rate"        value={metrics.pass_rate?.toFixed(1)}               unit="%" color="indigo" />
          <MetricCard label="Failure Rate"     value={metrics.failure_rate?.toFixed(1)}            unit="%" color="red" />
          <MetricCard label="Improvement"      value={metrics.improvement_percentage?.toFixed(1)}  unit="%" color="purple" />
          <MetricCard label="Security Issues"  value={metrics.security_issues}                              color="yellow" />
          <MetricCard label="Deployment Score" value={metrics.deployment_score?.toFixed(1)}        unit="%" color="cyan" />
          <MetricCard label="Iterations"       value={metrics.iteration_count}                              color="indigo" />
          <MetricCard label="Total Tests"      value={metrics.total_tests}                                   color="indigo" />
          <MetricCard label="Functions Detected" value={metrics.functions_detected}                          color="purple" />
          <MetricCard label="Functions Tested"   value={metrics.functions_tested}                            color="green" />
          <MetricCard label="Intents Gen."       value={metrics.intent_count}                                color="purple" />
          <MetricCard label="Mismatches"         value={metrics.mismatch_count}                              color="yellow" />
          {metrics.functions_improved > 0 && (
            <MetricCard label="Functions Improved" value={metrics.functions_improved} color="cyan" />
          )}
        </div>
      )}

      {/* Two-column: languages + file summary */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {/* Languages + Frameworks */}
        <div className="bg-gray-900 border border-gray-700 rounded-xl p-4">
          <p className="text-xs text-gray-500 uppercase tracking-wider mb-3">Detected Languages</p>
          {status?.languages?.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {status.languages.map((lang) => (
                <span key={lang} className="px-2.5 py-1 bg-indigo-900 text-indigo-300 rounded-full text-xs font-medium">
                  {lang}
                </span>
              ))}
            </div>
          ) : (
            <p className="text-gray-600 text-sm italic">Not yet detected</p>
          )}
          {summary?.scan_result?.frameworks?.length > 0 && (
            <div className="mt-3">
              <p className="text-xs text-gray-600 mb-1.5">Frameworks</p>
              <div className="flex flex-wrap gap-1.5">
                {summary.scan_result.frameworks.map((fw) => (
                  <span key={fw} className="px-2 py-0.5 bg-purple-900/60 text-purple-300 rounded text-xs">
                    {fw}
                  </span>
                ))}
              </div>
            </div>
          )}
          {summary?.scan_result?.build_systems?.length > 0 && (
            <div className="mt-3">
              <p className="text-xs text-gray-600 mb-1.5">Build Systems</p>
              <div className="flex flex-wrap gap-1.5">
                {summary.scan_result.build_systems.map((bs) => (
                  <span key={bs} className="px-2 py-0.5 bg-cyan-900/60 text-cyan-300 rounded text-xs">
                    {bs}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* File summary */}
        <div className="bg-gray-900 border border-gray-700 rounded-xl p-4">
          <p className="text-xs text-gray-500 uppercase tracking-wider mb-3">Project Files</p>
          {summary?.extracted_project?.exists ? (
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-gray-300 text-sm">
                <Folder size={14} className="text-indigo-400" />
                <span>{summary.extracted_project.file_count} files ingested</span>
                {summary.extracted_project.truncated && (
                  <span className="text-gray-500 text-xs">(showing first 200)</span>
                )}
              </div>
              {/* Top extensions */}
              <div className="flex flex-wrap gap-1.5 mt-1">
                {Object.entries(summary.extracted_project.extensions || {})
                  .sort((a, b) => b[1] - a[1])
                  .slice(0, 8)
                  .map(([ext, count]) => (
                    <span key={ext} className="px-2 py-0.5 bg-gray-800 text-gray-400 rounded text-xs">
                      {ext || 'no-ext'} ×{count}
                    </span>
                  ))}
              </div>
            </div>
          ) : (
            <p className="text-gray-600 text-sm italic">
              {isActive ? 'Ingestion in progress…' : 'No project files yet'}
            </p>
          )}
        </div>
      </div>

      {/* Dependencies panel */}
      {summary?.scan_result?.dependencies && Object.keys(summary.scan_result.dependencies).length > 0 && (
        <details className="bg-gray-900 border border-gray-700 rounded-xl p-4 mb-6">
          <summary className="text-xs text-gray-500 uppercase tracking-wider cursor-pointer hover:text-gray-300 transition-colors select-none">
            Dependencies ({Object.values(summary.scan_result.dependencies).reduce((acc, v) => acc + v.length, 0)} packages)
          </summary>
          <div className="mt-3 space-y-4">
            {Object.entries(summary.scan_result.dependencies).map(([lang, pkgs]) => (
              <div key={lang}>
                <p className="text-xs text-indigo-400 mb-1.5">{lang} ({pkgs.length})</p>
                <div className="flex flex-wrap gap-1.5">
                  {pkgs.map((pkg) => (
                    <span key={pkg} className="px-2 py-0.5 bg-gray-800 text-gray-400 rounded text-xs font-mono">
                      {pkg}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </details>
      )}

      {/* Improvement Loop — iteration history */}
      {summary?.iteration_history?.length > 0 && (
        <div className="bg-gray-900 border border-gray-700 rounded-xl p-4 mb-6">
          <p className="text-xs text-gray-500 uppercase tracking-wider mb-3">
            Improvement Loop — {summary.iteration_history.length} iteration{summary.iteration_history.length !== 1 ? 's' : ''}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-gray-500 border-b border-gray-800">
                  <th className="text-left pb-2 pr-4">Iter</th>
                  <th className="text-right pb-2 pr-4">Passed</th>
                  <th className="text-right pb-2 pr-4">Failed</th>
                  <th className="text-right pb-2 pr-4">Coverage</th>
                  <th className="text-right pb-2 pr-4">Pass Rate</th>
                  <th className="text-right pb-2">Improvement</th>
                </tr>
              </thead>
              <tbody>
                {[...summary.iteration_history].sort((a, b) => a.iteration - b.iteration).map((it) => (
                  <tr key={it.iteration} className="border-b border-gray-800/50">
                    <td className="py-1.5 pr-4 text-gray-400">#{it.iteration}</td>
                    <td className="py-1.5 pr-4 text-right text-green-400">{it.passed}</td>
                    <td className="py-1.5 pr-4 text-right text-red-400">{it.failed}</td>
                    <td className="py-1.5 pr-4 text-right text-cyan-400">{it.coverage?.toFixed(1)}%</td>
                    <td className="py-1.5 pr-4 text-right text-indigo-400">{it.pass_rate?.toFixed(1)}%</td>
                    <td className="py-1.5 text-right text-purple-400">
                      {it.improvement_pct != null ? `+${it.improvement_pct?.toFixed(1)}%` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Generated Tests panel — always visible once summary is available */}
      {summary && (
        <div className="bg-gray-900 border border-green-800 rounded-xl p-4 mb-6">
          <p className="text-xs text-green-500 uppercase tracking-wider mb-3">
            AI-Generated Tests ({summary.generated_test_files?.length ?? 0} file{(summary.generated_test_files?.length ?? 0) !== 1 ? 's' : ''})
          </p>
          {summary.generated_test_files?.length > 0 ? (
            <ul className="space-y-1">
              {summary.generated_test_files.map((f) => (
                <li key={f} className="flex items-center gap-2 font-mono text-xs text-green-300">
                  <FileText size={11} className="text-green-600 shrink-0" />
                  {f}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-gray-600 text-sm italic">
              {isActive ? 'Test generation in progress…' : 'No test files generated yet'}
            </p>
          )}
        </div>
      )}

      {/* Security Analysis panel */}
      <SecurityPanel security={security} />

      {/* Deployment Readiness panel */}
      <ReadinessPanel readiness={readiness} />

      {/* Function Intelligence panel */}
      <FunctionIntelligencePanel functions={functions} mismatches={mismatches} metrics={metrics} isActive={isActive} />

      {/* Tool Profile panel */}
      {summary?.tool_profile && (
        <div className="bg-gray-900 border border-gray-700 rounded-xl p-4 mb-6">
          <div className="flex items-center justify-between mb-3">
            <p className="text-xs text-gray-500 uppercase tracking-wider">Detected Toolchain</p>
            <span className="text-xs font-mono px-2 py-0.5 bg-gray-800 text-cyan-400 rounded">
              {summary.tool_profile.docker_image}
            </span>
          </div>
          <div className="space-y-4">
            {summary.tool_profile.languages.map((lt) => (
              <div key={lt.language} className="border border-gray-800 rounded-lg p-3">
                <p className="text-xs font-semibold text-indigo-400 mb-2">{lt.language}</p>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                  <div>
                    <span className="text-gray-600">Test framework</span>
                    <p className="text-green-400 font-mono">{lt.test_framework || '—'}</p>
                  </div>
                  <div>
                    <span className="text-gray-600">Coverage tool</span>
                    <p className="text-yellow-400 font-mono">{lt.coverage_tool || '—'}</p>
                  </div>
                  <div>
                    <span className="text-gray-600">Build tool</span>
                    <p className="text-cyan-400 font-mono">{lt.build_tool || '—'}</p>
                  </div>
                  <div>
                    <span className="text-gray-600">Test files found</span>
                    <p className="text-white font-mono">{lt.test_file_count}</p>
                  </div>
                </div>
                {lt.test_command && (
                  <div className="mt-2">
                    <span className="text-gray-600 text-xs">Test command</span>
                    <p className="font-mono text-xs text-gray-300 bg-gray-800 px-2 py-1 rounded mt-0.5 break-all">{lt.test_command}</p>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* File tree (collapsible) */}
      {summary?.extracted_project?.tree?.length > 0 && (
        <details className="bg-gray-900 border border-gray-700 rounded-xl p-4 mb-6">
          <summary className="text-xs text-gray-500 uppercase tracking-wider cursor-pointer hover:text-gray-300 transition-colors select-none">
            File Tree ({summary.extracted_project.file_count} files)
          </summary>
          <div className="mt-3 font-mono text-xs text-gray-400 max-h-48 overflow-y-auto space-y-0.5">
            {summary.extracted_project.tree.map((f, i) => (
              <div key={i} className="flex items-center gap-1.5">
                <FileText size={10} className="text-gray-600 shrink-0" />
                {f}
              </div>
            ))}
          </div>
        </details>
      )}

      {/* Logs — full visibility, no truncation */}
      <div className="bg-gray-900 border border-gray-700 rounded-xl p-4">
        <p className="text-xs text-gray-500 uppercase tracking-wider mb-3">
          Pipeline Logs {logs.length > 0 && <span className="text-gray-600">({logs.length} lines)</span>}
        </p>
        {logs.length === 0 ? (
          <p className="text-gray-600 text-sm italic">No logs yet…</p>
        ) : (
          <div className="font-mono text-xs space-y-0.5 max-h-[600px] overflow-y-auto">
            {logs.map((line, i) => <LogLine key={i} line={line} />)}
            <div ref={logsEndRef} />
          </div>
        )}
      </div>

      {auditResult && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="bg-gray-900 border border-purple-500/30 rounded-xl w-full max-w-4xl shadow-2xl flex flex-col max-h-[85vh]">
            <div className="flex items-center justify-between p-5 border-b border-gray-800 bg-gray-900/50">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-purple-900/30 rounded-lg">
                  <Brain size={22} className="text-purple-400" />
                </div>
                <div>
                  <h3 className="text-lg font-bold text-gray-100 leading-tight">Deterministic ML Security Audit</h3>
                  <p className="text-xs text-purple-400 font-medium">Local Ensemble Execution (Zero-API)</p>
                </div>
              </div>
              <button 
                onClick={() => setAuditResult(null)}
                className="p-1 text-gray-500 hover:text-white transition-colors"
                title="Close"
              >
                <X size={20} />
              </button>
            </div>
            
            <div className="p-0 overflow-y-auto custom-scrollbar">
              <table className="w-full text-left border-collapse">
                <thead className="bg-gray-800/80 sticky top-0 z-10">
                  <tr>
                    <th className="p-3 text-xs font-semibold text-gray-300 border-b border-gray-700 capitalize">Model</th>
                    <th className="p-3 text-xs font-semibold text-gray-300 border-b border-gray-700 capitalize">Item ID</th>
                    <th className="p-3 text-xs font-semibold text-gray-300 border-b border-gray-700 capitalize">Prediction</th>
                    <th className="p-3 text-xs font-semibold text-gray-300 border-b border-gray-700 capitalize">Confidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800">
                  {auditResult.map((row, idx) => (
                    <tr key={idx} className="hover:bg-gray-800/40 transition-colors">
                      <td className="p-3 text-sm font-medium text-gray-200">
                        {row.Model}
                      </td>
                      <td className="p-3 text-sm text-gray-400 font-mono text-xs">
                        {row.Item_ID}
                      </td>
                      <td className="p-3 text-sm">
                        <span className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
                          (() => {
                            const val = String(row.PredictionLabel || row.Prediction).toLowerCase();
                            if (val === 'low risk' || val === 'safe' || val === 'secure' || val === 'high quality') {
                              return 'bg-green-900/30 text-green-400 border-green-800/50';
                            }
                            if (val === 'medium risk' || val === 'medium quality' || val === 'medium') {
                              return 'bg-yellow-900/30 text-yellow-500 border-yellow-800/50';
                            }
                            return 'bg-red-900/30 text-red-500 border-red-800/50';
                          })()
                        }`}>
                          {row.PredictionLabel || row.Prediction}
                        </span>
                      </td>
                      <td className="p-3 text-sm text-gray-300">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs w-10 text-right">
                            {row.Probability ? (typeof row.Probability === 'number' ? (row.Probability * 100).toFixed(1) : parseFloat(row.Probability).toFixed(1)) : '100.0'}%
                          </span>
                          <div className="h-1.5 w-24 bg-gray-800 rounded-full overflow-hidden">
                            <div 
                              className="h-full bg-purple-500 rounded-full"
                              style={{ width: `${row.Probability ? parseFloat(row.Probability) * (typeof row.Probability === 'number' && row.Probability <= 1 ? 100 : 1) : 100}%` }}
                            />
                          </div>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            
            <div className="p-4 border-t border-gray-800 bg-gray-900/80 flex justify-between items-center text-xs text-gray-500">
              <p>Executed strictly via local weights in <code className="text-gray-400 bg-gray-800 px-1 rounded">autonova_ml_model/</code></p>
              <p>Total Classifications: <span className="font-bold text-gray-300">{auditResult.length}</span></p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
