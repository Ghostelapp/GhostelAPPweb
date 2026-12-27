import { motion } from "framer-motion";
import { useLang } from "@/context/LanguageContext";
import { BellRing, Download, FileImage, Mic, PhoneCall, ShieldCheck, UserRound, UsersRound } from "lucide-react";
import product from "@/content/product.json";
const icons = [UsersRound, FileImage, Mic, PhoneCall, BellRing, ShieldCheck, UserRound, Download];
export default function Features() {
  const { lang } = useLang();
  const copy = product[lang] || product.en;
  return <section id="features" data-testid="features-section" className="relative py-24 sm:py-32">
    <div className="max-w-7xl mx-auto px-6 lg:px-8">
      <div className="max-w-3xl mb-12">
        <h2 data-testid="features-title" className="font-display text-4xl sm:text-5xl font-extrabold text-white mb-4">{copy.featuresTitle}</h2>
        <p className="text-base text-zinc-400 leading-relaxed">{copy.featuresNote}</p>
      </div>
      <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
        {copy.features.map(([title, description], index) => {
          const Icon = icons[index];
          return <motion.div key={title} initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} data-testid={`feature-card-${index}`} className="surface surface-hover rounded-lg p-6">
            <Icon className="w-6 h-6 text-cyan-400 mb-5" />
            <h3 className="font-display text-lg font-bold text-white mb-2">{title}</h3>
            <p className="text-sm text-zinc-400 leading-relaxed">{description}</p>
          </motion.div>;
        })}
      </div>
    </div>
  </section>;
}
