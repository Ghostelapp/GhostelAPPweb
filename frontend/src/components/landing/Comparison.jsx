import { useLang } from "@/context/LanguageContext";
import product from "@/content/product.json";
// Keep the anchor for existing links; describe our own availability.
export default function Comparison() {
  const { lang } = useLang();
  const copy = product[lang] || product.en;
  return <section id="comparison" data-testid="availability-section" className="py-24">
    <div className="max-w-5xl mx-auto px-6 lg:px-8">
      <h2 className="font-display text-4xl sm:text-5xl font-extrabold text-white mb-5">{copy.availabilityTitle}</h2>
      <p className="text-zinc-400 leading-relaxed mb-8">{copy.availabilityNote}</p>
      <dl className="divide-y divide-white/10 rounded-xl border border-white/10 px-6">
        {copy.availability.map(([platform, status]) => <div key={platform} className="grid gap-2 sm:grid-cols-[1fr_2fr] py-5"><dt className="font-bold text-cyan-300">{platform}</dt><dd className="text-zinc-300">{status}</dd></div>)}
      </dl>
    </div>
  </section>;
}
