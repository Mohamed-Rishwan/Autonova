import UploadForm from '../components/UploadForm'
import { Zap } from 'lucide-react'

export default function UploadPage() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center px-4 py-16">
      {/* Header */}
      <div className="flex items-center gap-3 mb-3">
        <div className="bg-indigo-600 p-2 rounded-xl">
          <Zap size={28} className="text-white" />
        </div>
        <h1 className="text-4xl font-bold tracking-tight">
          AUTO<span className="text-indigo-400">NOVA</span>
        </h1>
      </div>
      <p className="text-gray-400 text-center mb-10 max-w-lg">
        An Autonomous AI Agent for End-to-End Software Understanding, Testing, Self-Improvement, and Deployment Readiness Evaluation
      </p>

      <UploadForm />

      <p className="mt-8 text-gray-600 text-xs">
        Supports Python · Java · C · JavaScript projects
      </p>
    </div>
  )
}
