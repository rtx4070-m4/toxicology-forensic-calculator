import { Routes, Route, NavLink, useLocation } from 'react-router-dom'
import { useState } from 'react'
import {
  FlaskConical, Thermometer, Activity, Scale, ArrowLeftRight,
  BookOpen, Moon, Sun, Menu, X, ChevronRight, AlertTriangle
} from 'lucide-react'
import { useDarkMode } from './hooks/useDarkMode'
import BACCalculator from './components/toxicology/BACCalculator'
import HalfLifeCalculator from './components/toxicology/HalfLifeCalculator'
import UnitConverter from './components/toxicology/UnitConverter'
import ToxicityInterpreter from './components/toxicology/ToxicityInterpreter'
import AlgorMortisCalc from './components/forensic/AlgorMortisCalc'
import RigorMortisCalc from './components/forensic/RigorMortisCalc'
import BodyMetricsCalc from './components/forensic/BodyMetricsCalc'
import SubstanceReference from './components/shared/SubstanceReference'

const NAV_GROUPS = [
  {
    label: 'Toxicology',
    icon: FlaskConical,
    color: 'text-blue-500',
    items: [
      { path: '/bac', label: 'BAC Calculator', icon: Activity, desc: 'Widmark formula' },
      { path: '/half-life', label: 'Drug Half-Life', icon: FlaskConical, desc: 'Concentration decay' },
      { path: '/converter', label: 'Unit Converter', icon: ArrowLeftRight, desc: 'mg/dL ↔ mmol/L' },
      { path: '/toxicity', label: 'Toxicity Check', icon: AlertTriangle, desc: 'Risk classification' },
    ],
  },
  {
    label: 'Forensic Medicine',
    icon: Thermometer,
    color: 'text-teal-500',
    items: [
      { path: '/algor-mortis', label: 'Time of Death', icon: Thermometer, desc: 'Algor mortis / PMI' },
      { path: '/rigor-mortis', label: 'Rigor Mortis', icon: Scale, desc: 'Staging & PMI' },
      { path: '/body-metrics', label: 'Body Metrics', icon: Scale, desc: 'BMI, BSA, IBW' },
    ],
  },
  {
    label: 'Reference',
    icon: BookOpen,
    color: 'text-violet-500',
    items: [
      { path: '/substances', label: 'Substance DB', icon: BookOpen, desc: 'Toxicity ranges' },
    ],
  },
]

export const ALL_NAV_ITEMS = NAV_GROUPS.flatMap(g => g.items)

export default function App() {
  const { dark, toggle } = useDarkMode()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const location = useLocation()
  const currentRoute = ALL_NAV_ITEMS.find(i => i.path === location.pathname)

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 font-body">
      {sidebarOpen && (
        <div className="fixed inset-0 bg-black/50 z-20 lg:hidden" onClick={() => setSidebarOpen(false)} />
      )}

      {/* Sidebar */}
      <aside className={`fixed top-0 left-0 h-full w-64 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 z-30 flex flex-col transition-transform duration-300 ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'} lg:translate-x-0 lg:static lg:z-auto`}>
        <div className="h-16 flex items-center justify-between px-5 border-b border-slate-200 dark:border-slate-800 shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
              <FlaskConical size={16} className="text-white" />
            </div>
            <div>
              <span className="font-display text-base leading-none text-slate-900 dark:text-white">ForensiCalc</span>
              <div className="text-[10px] text-slate-400 dark:text-slate-500 leading-none mt-0.5">v1.0</div>
            </div>
          </div>
          <button onClick={() => setSidebarOpen(false)} className="lg:hidden p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X size={16} className="text-slate-500" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-4 px-3">
          {NAV_GROUPS.map(group => (
            <div key={group.label} className="mb-5">
              <div className="flex items-center gap-1.5 px-2 mb-1.5">
                <group.icon size={12} className={group.color} />
                <span className="text-[10px] font-bold uppercase tracking-widest text-slate-400 dark:text-slate-500">{group.label}</span>
              </div>
              <ul className="space-y-0.5">
                {group.items.map(item => (
                  <li key={item.path}>
                    <NavLink
                      to={item.path}
                      onClick={() => setSidebarOpen(false)}
                      className={({ isActive }) =>
                        `flex items-center gap-3 px-3 py-2 rounded-xl text-sm transition-all duration-150 group ${isActive ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'}`
                      }
                    >
                      {({ isActive }) => (
                        <>
                          <item.icon size={15} className={isActive ? 'text-white' : 'text-slate-400 group-hover:text-slate-600 dark:group-hover:text-slate-300'} />
                          <div className="flex-1 min-w-0">
                            <div className="font-medium leading-none">{item.label}</div>
                            <div className={`text-[10px] mt-0.5 ${isActive ? 'text-blue-100' : 'text-slate-400 dark:text-slate-600'}`}>{item.desc}</div>
                          </div>
                          {isActive && <ChevronRight size={12} className="text-blue-200 shrink-0" />}
                        </>
                      )}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-200 dark:border-slate-800 shrink-0">
          <div className="text-[10px] text-slate-400 dark:text-slate-600 text-center leading-relaxed">
            For educational use only.<br />Not for clinical decisions.
          </div>
        </div>
      </aside>

      {/* Main */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 flex items-center px-4 lg:px-6 gap-4 shrink-0 sticky top-0 z-10">
          <button onClick={() => setSidebarOpen(true)} className="lg:hidden p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500" aria-label="Open menu">
            <Menu size={18} />
          </button>
          <div className="flex-1 min-w-0">
            {currentRoute ? (
              <div>
                <h1 className="text-base font-semibold text-slate-900 dark:text-white truncate">{currentRoute.label}</h1>
                <p className="text-xs text-slate-400 dark:text-slate-500">{currentRoute.desc}</p>
              </div>
            ) : (
              <h1 className="text-base font-semibold text-slate-900 dark:text-white">Forensic Medicine & Toxicology Calculator</h1>
            )}
          </div>
          <button onClick={toggle} className="p-2 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 transition-colors" aria-label={dark ? 'Light mode' : 'Dark mode'}>
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </header>

        <main className="flex-1 overflow-auto p-4 lg:p-6">
          {location.pathname === '/' && <LandingPage />}
          <Routes>
            <Route path="/bac" element={<BACCalculator />} />
            <Route path="/half-life" element={<HalfLifeCalculator />} />
            <Route path="/converter" element={<UnitConverter />} />
            <Route path="/toxicity" element={<ToxicityInterpreter />} />
            <Route path="/algor-mortis" element={<AlgorMortisCalc />} />
            <Route path="/rigor-mortis" element={<RigorMortisCalc />} />
            <Route path="/body-metrics" element={<BodyMetricsCalc />} />
            <Route path="/substances" element={<SubstanceReference />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

function LandingPage() {
  return (
    <div className="max-w-4xl mx-auto animate-fade-in">
      <div className="text-center py-10">
        <div className="inline-flex items-center justify-center w-20 h-20 bg-blue-600 rounded-3xl mb-6 shadow-lg shadow-blue-500/25">
          <FlaskConical size={36} className="text-white" />
        </div>
        <h1 className="font-display text-4xl text-slate-900 dark:text-white mb-3">ForensiCalc</h1>
        <p className="text-lg text-slate-500 dark:text-slate-400 max-w-xl mx-auto leading-relaxed">
          Scientific calculator for forensic medicine and clinical toxicology. Select a module from the sidebar to begin.
        </p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {ALL_NAV_ITEMS.map((item, i) => (
          <NavLink
            key={item.path}
            to={item.path}
            style={{ animationDelay: `${i * 40}ms` }}
            className="card p-5 hover:shadow-md hover:border-blue-200 dark:hover:border-blue-800 transition-all duration-200 group animate-slide-up"
          >
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 bg-blue-500/10 dark:bg-blue-500/20 rounded-xl flex items-center justify-center shrink-0 group-hover:bg-blue-500/20 transition-colors">
                <item.icon size={18} className="text-blue-600 dark:text-blue-400" />
              </div>
              <div>
                <div className="font-semibold text-slate-900 dark:text-white text-sm group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">{item.label}</div>
                <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{item.desc}</div>
              </div>
            </div>
          </NavLink>
        ))}
      </div>
      <div className="mt-6 p-4 rounded-2xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50">
        <div className="flex gap-3">
          <AlertTriangle size={18} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <p className="text-sm text-amber-800 dark:text-amber-200">
            <strong>Disclaimer:</strong> This tool is for educational and reference purposes only. Results must be interpreted by qualified medical or forensic professionals. Not for use as the sole basis for clinical or legal decisions.
          </p>
        </div>
      </div>
    </div>
  )
}
