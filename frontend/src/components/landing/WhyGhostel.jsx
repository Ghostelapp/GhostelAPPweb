import { useLang } from "@/context/LanguageContext";
import { KeyRound, LockKeyhole, ShieldCheck } from "lucide-react";
import product from "@/content/product.json";
const icons = [KeyRound, LockKeyhole, ShieldCheck];
export default function WhyGhostel() {
  const { lang } = useLang();
  const copy = product[lang] || product.en;
  return <section id="why" data-testid="security-section" className="py-24 border-y border-white/5">
    <div className="max-w-7xl mx-auto px-6 lg:px-8">
      <h2 className="font-display text-4xl sm:text-5xl font-extrabold text-white mb-10">{copy.securityTitle}</h2>
      <div className="grid md:grid-cols-3 gap-8">
        {copy.security.map(([title, description], index) => {
          const Icon = icons[index];
          return <div key={title}><Icon className="text-cyan-400 w-6 h-6 mb-4" /><h3 className="font-bold text-white mb-3">{title}</h3><p className="text-zinc-400 leading-relaxed text-sm">{description}</p></div>;
        })}
      </div>
      <div className="mt-10 space-y-3 rounded-xl border border-cyan-400/20 bg-cyan-400/5 p-6 text-sm text-zinc-300 leading-relaxed">
        <p data-testid="security-scope">{copy.securityNote}</p><p>{copy.timers}</p><p>{copy.callsNote}</p>
      </div>
    </div>
  </section>;
}
