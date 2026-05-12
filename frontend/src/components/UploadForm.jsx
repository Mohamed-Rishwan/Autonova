import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Upload, FolderOpen, FileArchive, GitBranch, Loader2 } from 'lucide-react'
import { uploadFolder, uploadZip, uploadRepo } from '../services/api'

const TABS = [
  { id: 'folder', label: 'Local Folder', icon: FolderOpen },
  { id: 'zip',    label: 'ZIP Archive',  icon: FileArchive },
  { id: 'repo',   label: 'Git Repo',     icon: GitBranch },
]

export default function UploadForm() {
  const [tab, setTab] = useState('folder')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [repoUrl, setRepoUrl] = useState('')
  const navigate = useNavigate()

  const handleFolderUpload = async (e) => {
    const files = Array.from(e.target.files)
    if (!files.length) return
    setLoading(true)
    setError(null)
    try {
      const res = await uploadFolder(files)
      navigate(`/job/${res.data.job_id}`)
    } catch (err) {
      setError(err.message || err.response?.data?.detail || 'Upload failed.')
    } finally {
      setLoading(false)
    }
  }

  const handleZipUpload = async (e) => {
    const file = e.target.files[0]
    if (!file) return
    setLoading(true)
    setError(null)
    try {
      const res = await uploadZip(file)
      navigate(`/job/${res.data.job_id}`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Upload failed.')
    } finally {
      setLoading(false)
    }
  }

  const handleRepoSubmit = async (e) => {
    e.preventDefault()
    if (!repoUrl.trim()) return
    setLoading(true)
    setError(null)
    try {
      const res = await uploadRepo(repoUrl.trim())
      navigate(`/job/${res.data.job_id}`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to queue repo.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="w-full max-w-xl">
      {/* Tabs */}
      <div className="flex rounded-t-xl overflow-hidden border border-gray-700">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => { setTab(id); setError(null) }}
            className={`flex-1 flex items-center justify-center gap-2 py-3 text-sm font-medium transition-colors
              ${tab === id
                ? 'bg-indigo-600 text-white'
                : 'bg-gray-900 text-gray-400 hover:bg-gray-800 hover:text-gray-200'}`}
          >
            <Icon size={16} />
            {label}
          </button>
        ))}
      </div>

      {/* Panel */}
      <div className="border border-t-0 border-gray-700 rounded-b-xl bg-gray-900 p-6">
        {error && (
          <div className="mb-4 px-4 py-3 bg-red-900/40 border border-red-700 rounded-lg text-red-300 text-sm">
            {error}
          </div>
        )}

        {tab === 'folder' && (
          <label className="flex flex-col items-center justify-center gap-3 border-2 border-dashed border-gray-600 rounded-xl p-10 cursor-pointer hover:border-indigo-500 transition-colors">
            <FolderOpen size={40} className="text-indigo-400" />
            <span className="text-gray-300 font-medium">Click to select a project folder</span>
            <span className="text-gray-500 text-xs">All files inside will be uploaded</span>
            <input
              type="file"
              webkitdirectory=""
              multiple
              className="hidden"
              onChange={handleFolderUpload}
              disabled={loading}
            />
            {loading && <Loader2 size={20} className="animate-spin text-indigo-400" />}
          </label>
        )}

        {tab === 'zip' && (
          <label className="flex flex-col items-center justify-center gap-3 border-2 border-dashed border-gray-600 rounded-xl p-10 cursor-pointer hover:border-indigo-500 transition-colors">
            <FileArchive size={40} className="text-indigo-400" />
            <span className="text-gray-300 font-medium">Click to select a ZIP file</span>
            <span className="text-gray-500 text-xs">.zip archives only</span>
            <input
              type="file"
              accept=".zip"
              className="hidden"
              onChange={handleZipUpload}
              disabled={loading}
            />
            {loading && <Loader2 size={20} className="animate-spin text-indigo-400" />}
          </label>
        )}

        {tab === 'repo' && (
          <form onSubmit={handleRepoSubmit} className="flex flex-col gap-4">
            <div className="flex flex-col gap-2">
              <label className="text-sm text-gray-400">Git Repository URL</label>
              <input
                type="text"
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                placeholder="https://github.com/user/repo.git"
                className="w-full bg-gray-800 border border-gray-600 rounded-lg px-4 py-3 text-gray-100 placeholder-gray-500 focus:outline-none focus:border-indigo-500 transition-colors"
                disabled={loading}
              />
            </div>
            <button
              type="submit"
              disabled={loading || !repoUrl.trim()}
              className="flex items-center justify-center gap-2 bg-indigo-600 hover:bg-indigo-500 disabled:bg-gray-700 disabled:cursor-not-allowed text-white font-medium py-3 rounded-lg transition-colors"
            >
              {loading ? <Loader2 size={16} className="animate-spin" /> : <Upload size={16} />}
              {loading ? 'Queuing…' : 'Analyze Repository'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
