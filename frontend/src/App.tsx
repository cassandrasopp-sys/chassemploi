/**
 * Routage de l'application.
 *
 * - `/connexion` et `/inscription` sont publiques ; tout le reste passe par `Protected`, qui
 *   attend la réponse de `/auth/me` puis redirige vers la connexion en mémorisant la page voulue.
 * - Chaque page est chargée à la demande (`lazy`) : le premier affichage ne télécharge que la
 *   coque et la page visitée.
 * - Le client HTTP émet l'événement `ce:unauthorized` sur un 401 : la session est alors vidée
 *   du cache et l'utilisatrice renvoyée à la connexion.
 */
import { useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { LogoMark } from "./components/layout/Logo";
import { Spinner } from "./components/ui/primitives";
import { useMe } from "./lib/hooks";
import { AuthPage } from "./pages/AuthPage";

// Découpage par page : chaque écran n'est chargé qu'à sa première visite.
const HomePage = lazy(() => import("./pages/HomePage"));
const ProgressPage = lazy(() => import("./pages/ProgressPage"));
const JobsPage = lazy(() => import("./pages/JobsPage"));
const JobDetailPage = lazy(() => import("./pages/JobDetailPage"));
const ApplicationsPage = lazy(() => import("./pages/ApplicationsPage"));
const CvStudioPage = lazy(() => import("./pages/CvStudioPage"));
const RecruitersPage = lazy(() => import("./pages/RecruitersPage"));
const MarketPage = lazy(() => import("./pages/MarketPage"));
const CoachPage = lazy(() => import("./pages/CoachPage"));
const NotificationsPage = lazy(() => import("./pages/NotificationsPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));

function FullScreenLoader() {
  return (
    <div className="grid min-h-dvh place-items-center" role="status" aria-label="Chargement de ChassEmploi">
      <div className="flex flex-col items-center gap-4">
        <LogoMark size={56} className="animate-pulse" />
        <Spinner />
      </div>
    </div>
  );
}

function PageLoader() {
  return (
    <div className="grid min-h-[40dvh] place-items-center">
      <Spinner />
    </div>
  );
}

function Protected() {
  const { data, isLoading } = useMe();
  const location = useLocation();
  if (isLoading) return <FullScreenLoader />;
  if (!data) return <Navigate to="/connexion" replace state={{ from: location.pathname + location.search }} />;
  return <AppShell />;
}

export function App() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  useEffect(() => {
    // Session expirée détectée par le client HTTP : retour à l'écran de connexion.
    const onUnauthorized = () => {
      queryClient.setQueryData(["me"], null);
      navigate("/connexion");
    };
    window.addEventListener("ce:unauthorized", onUnauthorized);
    return () => window.removeEventListener("ce:unauthorized", onUnauthorized);
  }, [queryClient, navigate]);

  return (
    <Suspense fallback={<PageLoader />}>
      <Routes>
        <Route path="/connexion" element={<AuthPage mode="login" />} />
        <Route path="/inscription" element={<AuthPage mode="register" />} />
        <Route element={<Protected />}>
          <Route index element={<HomePage />} />
          <Route path="progression" element={<ProgressPage />} />
          <Route path="offres" element={<JobsPage view="explore" />} />
          <Route path="offres/:id" element={<JobDetailPage />} />
          <Route path="recommandations" element={<JobsPage view="recommendations" />} />
          <Route path="favoris" element={<JobsPage view="favorites" />} />
          <Route path="candidatures" element={<ApplicationsPage />} />
          <Route path="cv" element={<CvStudioPage />} />
          <Route path="recruteurs" element={<RecruitersPage />} />
          <Route path="marche" element={<MarketPage />} />
          <Route path="coach" element={<CoachPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="parametres" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
