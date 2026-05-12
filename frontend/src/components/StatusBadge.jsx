const STATUS_STYLES = {
  pending:               'bg-gray-700 text-gray-300',
  uploaded:              'bg-blue-900 text-blue-300',
  analyzing:             'bg-purple-900 text-purple-300',
  intent_generated:      'bg-indigo-900 text-indigo-300',
  behavior_analyzed:     'bg-fuchsia-900 text-fuchsia-300',
  logic_analyzed:        'bg-violet-900 text-violet-300',
  test_generated:        'bg-cyan-900 text-cyan-300',
  test_executed:         'bg-teal-900 text-teal-300',
  improving:             'bg-yellow-900 text-yellow-300',
  security_analysis:     'bg-orange-900 text-orange-300',
  readiness_check:       'bg-teal-900 text-teal-300',
  generating_docs:       'bg-sky-800 text-sky-300',
  reporting:             'bg-sky-900 text-sky-300',
  packaging:             'bg-indigo-900 text-indigo-300',
  completed:             'bg-green-900 text-green-300',
  failed:                'bg-red-900 text-red-300',
  cancelled:             'bg-gray-800 text-gray-400',
}

export default function StatusBadge({ status }) {
  const cls = STATUS_STYLES[status] ?? 'bg-gray-700 text-gray-300'
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase tracking-wide ${cls}`}>
      {status?.replace(/_/g, ' ')}
    </span>
  )
}
