import { fr } from "@codegouvfr/react-dsfr";
import { Footer } from "@codegouvfr/react-dsfr/Footer";
import { Header } from "@codegouvfr/react-dsfr/Header";
import { headerFooterDisplayItem } from "@codegouvfr/react-dsfr/Display";
import { SkipLinks } from "@codegouvfr/react-dsfr/SkipLinks";
import { useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import { AuthProvider, useAuth } from "./lib/auth";
import { ConfigProvider, useConfig } from "./lib/config";
import { AboutPage } from "./pages/AboutPage";
import { AccessibilityPage } from "./pages/AccessibilityPage";
import { AdminPage } from "./pages/AdminPage";
import { DictionariesPage } from "./pages/DictionariesPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { HelpPage } from "./pages/HelpPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TextPage } from "./pages/TextPage";
import { ToolsPage } from "./pages/ToolsPage";

const NAV = [
  { path: "/", text: "Texte" },
  { path: "/documents", text: "Documents" },
  { path: "/outils", text: "Outils linguistiques" },
  { path: "/dictionnaires", text: "Dictionnaires" },
  { path: "/parametres", text: "Paramètres" },
  { path: "/aide", text: "Aide" },
];

const TITLES: Record<string, string> = {
  "/": "Correction de texte",
  "/documents": "Correction de documents",
  "/outils": "Outils linguistiques",
  "/dictionnaires": "Dictionnaires",
  "/parametres": "Paramètres",
  "/aide": "Aide",
  "/administration": "Administration",
  "/a-propos": "À propos et licences",
  "/accessibilite": "Accessibilité",
};

function Layout() {
  const { config } = useConfig();
  const { session, reload } = useAuth();
  const loc = useLocation();
  const mustLogin = session !== null && session.mode !== "aucune" && !session.connecte;
  const logout = async () => {
    const r = await api<{ fin_de_session: string | null }>("/auth/deconnexion", { method: "POST" });
    if (r.fin_de_session) window.location.assign(r.fin_de_session);
    else await reload();
  };
  const name = config?.instance_name || "Correcteur";
  const neutral = config?.theme === "neutre";

  useEffect(() => {
    document.title = `${TITLES[loc.pathname] ?? "Page introuvable"} — ${name}`;
  }, [loc.pathname, name]);

  useEffect(() => {
    document.documentElement.classList.toggle("theme-neutre", neutral);
    // Icône d'onglet sans Marianne pour les organisations hors services de l'État.
    const icon = document.querySelector<HTMLLinkElement>("link[rel=icon]");
    if (icon) icon.href = neutral ? "/favicon-neutre.svg" : "/dsfr/favicon/favicon.svg?v=1.14.2";
  }, [neutral]);

  const navigation = NAV.map((n) => ({
    text: n.text,
    linkProps: { to: n.path },
    isActive: n.path === "/" ? loc.pathname === "/" : loc.pathname.startsWith(n.path),
  }));

  return (
    <>
      <SkipLinks
        links={[
          { anchor: "#contenu", label: "Contenu" },
          { anchor: "#header-navigation", label: "Menu" },
          { anchor: "#pied-de-page", label: "Pied de page" },
        ]}
      />
      <Header
        brandTop={neutral ? <>{name}</> : <>République<br />Française</>}
        serviceTitle={neutral ? undefined : name}
        serviceTagline="Correction orthographique, grammaticale et typographique, sur votre réseau"
        homeLinkProps={{ to: "/", title: `Accueil — ${name}` }}
        classes={neutral ? { logo: "logo-neutre" } : undefined}
        navigation={mustLogin ? undefined : navigation}
        quickAccessItems={[
          headerFooterDisplayItem,
          ...(config?.features.admin && !mustLogin
            ? [{ iconId: "fr-icon-settings-5-line" as const, text: "Administration", linkProps: { to: "/administration" } }]
            : []),
          ...(session && session.mode !== "aucune" && session.connecte
            ? [
                {
                  iconId: "fr-icon-logout-box-r-line" as const,
                  text: `Se déconnecter${session.nom ? ` (${session.nom})` : ""}`,
                  buttonProps: { onClick: () => void logout() },
                },
              ]
            : []),
        ]}
      />
      <main id="contenu" tabIndex={-1} className={fr.cx("fr-pb-6w")}>
        {mustLogin ? (
          <LoginPage />
        ) : (
          <Routes>
            <Route path="/" element={<TextPage />} />
            <Route path="/documents" element={<DocumentsPage />} />
            <Route path="/outils" element={<ToolsPage />} />
            <Route path="/dictionnaires" element={<DictionariesPage />} />
            <Route path="/parametres" element={<SettingsPage />} />
            <Route path="/aide" element={<HelpPage />} />
            <Route path="/administration" element={<AdminPage />} />
            <Route path="/a-propos" element={<AboutPage />} />
            <Route path="/licences" element={<Navigate to="/a-propos" replace />} />
            <Route path="/accessibilite" element={<AccessibilityPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        )}
      </main>
      <Footer
        id="pied-de-page"
        accessibility="non compliant"
        accessibilityLinkProps={{ to: "/accessibilite" }}
        brandTop={neutral ? <>{name}</> : <>République<br />Française</>}
        homeLinkProps={{ to: "/", title: `Accueil — ${name}` }}
        classes={neutral ? { logo: "logo-neutre" } : undefined}
        contentDescription={
          <>
            Logiciel libre de correction linguistique du français, publié sous licence EUPL-1.2. Il fonctionne
            entièrement sur le réseau de l’organisation : aucun texte n’est transmis à un service extérieur, aucun
            texte n’est conservé après traitement.
          </>
        }
        domains={[]}
        license={
          <>
            Sauf mention contraire, le code de ce logiciel est publié sous licence{" "}
            <a href="https://joinup.ec.europa.eu/collection/eupl/eupl-text-eupl-12" target="_blank" rel="noopener noreferrer">
              EUPL-1.2
            </a>
            . Les composants tiers conservent leur propre licence.
          </>
        }
        bottomItems={[
          { text: "À propos et licences", linkProps: { to: "/a-propos" } },
          { text: "Aide", linkProps: { to: "/aide" } },
          { text: "Documentation de l’API", linkProps: { href: "/api-docs/" } },
          headerFooterDisplayItem,
        ]}
      />
    </>
  );
}

export function App() {
  return (
    <ConfigProvider>
      <AuthProvider>
        <Layout />
      </AuthProvider>
    </ConfigProvider>
  );
}
