/**
 * Connexion et inscription (même écran, deux modes).
 *
 * Validation côté client avec Zod (mêmes règles que l'API : 10 caractères minimum à
 * l'inscription) ; l'API reste l'autorité et son message d'erreur est affiché tel quel.
 * Après succès, le cache de `/auth/me` est invalidé puis l'utilisatrice est renvoyée vers la
 * page qu'elle visait.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { Bot, FileText, Radar, ShieldCheck } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";
import { Logo } from "@/components/layout/Logo";
import { Button, Field, Input } from "@/components/ui/primitives";
import { api, ApiError } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { Me } from "@/lib/types";

const loginSchema = z.object({
  email: z.email("Adresse email invalide."),
  password: z.string().min(1, "Mot de passe requis."),
  full_name: z.string().optional(),
});
const registerSchema = z.object({
  email: z.email("Adresse email invalide."),
  password: z.string().min(10, "10 caractères minimum."),
  full_name: z.string().min(1, "Votre nom est requis."),
});
type FormValues = z.infer<typeof loginSchema>;

const HIGHLIGHTS = [
  { icon: Radar, title: "Trouver", text: "Collecte multi-sources via des API officielles, dédoublonnée et vérifiée." },
  { icon: Bot, title: "Analyser", text: "Score de compatibilité expliqué, compétences manquantes, risques identifiés." },
  { icon: FileText, title: "Candidater", text: "CV et lettres adaptés à chaque offre, sans jamais altérer vos faits." },
  { icon: ShieldCheck, title: "Évoluer", text: "Suivi de candidatures, marché, et coaching — vos données restent les vôtres." },
];

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { data: me, isLoading } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const [serverError, setServerError] = useState<string | null>(null);
  const isRegister = mode === "register";
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(isRegister ? registerSchema : loginSchema) });

  if (!isLoading && me) return <Navigate to="/" replace />;

  const onSubmit = async (values: FormValues) => {
    setServerError(null);
    try {
      await api.post<Me>(isRegister ? "/auth/register" : "/auth/login", values);
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      navigate((location.state as { from?: string } | null)?.from ?? "/", { replace: true });
    } catch (error) {
      setServerError(error instanceof ApiError ? error.message : "Erreur inattendue.");
    }
  };

  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden border-r border-line p-12 lg:flex lg:flex-col lg:justify-between">
        <div aria-hidden className="absolute -top-32 -left-24 h-96 w-96 rounded-full bg-primary/25 blur-[110px]" />
        <div aria-hidden className="absolute right-0 bottom-0 h-80 w-80 rounded-full bg-accent/20 blur-[110px]" />
        <Logo className="relative" />
        <div className="relative">
          <motion.h1
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="max-w-lg text-5xl leading-[1.08] font-semibold"
          >
            Trouver. Analyser. <span className="text-brand">Candidater. Évoluer.</span>
          </motion.h1>
          <p className="mt-5 max-w-md text-muted">
            Votre cockpit de recherche d'emploi : un agent qui collecte et analyse les offres pendant que vous préparez les candidatures qui comptent.
          </p>
          <ul className="mt-10 grid max-w-xl gap-4 sm:grid-cols-2">
            {HIGHLIGHTS.map(({ icon: Icon, title, text }, index) => (
              <motion.li
                key={title}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.15 + index * 0.08 }}
                className="glass rounded-2xl border border-line p-4"
              >
                <Icon className="h-5 w-5 text-primary-text" aria-hidden />
                <p className="mt-2 text-sm font-semibold">{title}</p>
                <p className="mt-1 text-xs leading-relaxed text-muted">{text}</p>
              </motion.li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-muted">Données hébergées sur votre instance · Aucune candidature envoyée sans votre accord.</p>
      </section>

      <section className="flex items-center justify-center p-6 sm:p-12">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="w-full max-w-sm">
          <Logo className="mb-10 lg:hidden" />
          <h2 className="text-2xl font-semibold">{isRegister ? "Créer votre espace" : "Bon retour"}</h2>
          <p className="mt-1.5 text-sm text-muted">
            {isRegister ? "Quelques secondes suffisent pour démarrer." : "Connectez-vous pour retrouver vos offres et candidatures."}
          </p>
          <form onSubmit={handleSubmit(onSubmit)} noValidate className="mt-8 space-y-4">
            {isRegister && (
              <Field label="Nom complet" htmlFor="full_name" error={errors.full_name?.message}>
                <Input id="full_name" autoComplete="name" {...register("full_name")} />
              </Field>
            )}
            <Field label="Adresse email" htmlFor="email" error={errors.email?.message}>
              <Input id="email" type="email" autoComplete="email" {...register("email")} />
            </Field>
            <Field label="Mot de passe" htmlFor="password" error={errors.password?.message} hint={isRegister ? "10 caractères minimum." : undefined}>
              <Input id="password" type="password" autoComplete={isRegister ? "new-password" : "current-password"} {...register("password")} />
            </Field>
            {serverError && (
              <p role="alert" className="rounded-xl border border-danger/30 bg-danger/10 px-3.5 py-2.5 text-sm text-danger">
                {serverError}
              </p>
            )}
            <Button type="submit" size="lg" className="w-full" loading={isSubmitting}>
              {isRegister ? "Créer mon compte" : "Se connecter"}
            </Button>
          </form>
          <p className="mt-6 text-center text-sm text-muted">
            {isRegister ? "Déjà un compte ? " : "Pas encore de compte ? "}
            <Link to={isRegister ? "/connexion" : "/inscription"} className="font-medium text-primary-text hover:underline">
              {isRegister ? "Se connecter" : "Créer un compte"}
            </Link>
          </p>
        </motion.div>
      </section>
    </div>
  );
}
