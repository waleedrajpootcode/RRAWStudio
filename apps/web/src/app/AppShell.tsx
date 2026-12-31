import { useEffect, useState } from "react";
import StudioLayout from "../layouts/StudioLayout";
import DashboardPage from "../pages/DashboardPage";
import ProjectsPage from "../pages/ProjectsPage";
import ProjectWorkspacePage from "../pages/ProjectWorkspacePage";
import UniversePage from "../pages/UniversePage";
import CharactersPage from "../pages/CharactersPage";
import StoryPage from "../pages/StoryPage";
import EpisodesPage from "../pages/EpisodesPage";
import ShotStudioPage from "../pages/ShotStudioPage";
import AIStudioPage from "../pages/AIStudio";
import RenderCenter from "../m90/RenderCenter";
import { ProjectProvider } from "./ProjectContext";

const routeMap: Record<string, string> = {
  "/": "Dashboard",
  "/projects": "Projects",
  "/ai-studio": "AI Studio",
  "/render": "Render",
};

function projectIdFromPath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)$/);
  return match?.[1] ?? null;
}

function projectIdFromUniversePath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)\/universe$/);
  return match?.[1] ?? null;
}

function projectIdFromCharactersPath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)\/characters$/);
  return match?.[1] ?? null;
}

function projectIdFromStoryPath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)\/story$/);
  return match?.[1] ?? null;
}

function projectIdFromEpisodesPath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)\/episodes$/);
  return match?.[1] ?? null;
}

function projectIdFromShotsPath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)\/shots$/);
  return match?.[1] ?? null;
}

function projectIdFromRenderPath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)\/render$/);
  return match?.[1] ?? null;
}

function projectIdFromAIStudioPath(pathname: string) {
  const match = pathname.match(/^\/projects\/([^/]+)\/ai-studio$/);
  return match?.[1] ?? null;
}

const pathForItem: Record<string, string> = {
  Dashboard: "/",
  Projects: "/projects",
  "AI Studio": "/ai-studio",
  Universe: "/universe",
  Characters: "/characters",
  Story: "/story",
  Episodes: "/episodes",
  Shots: "/shots",
  Render: "/render",
};

const projectScopedSlugForItem: Record<string, string> = {
  Universe: "universe",
  Characters: "characters",
  Story: "story",
  Episodes: "episodes",
  Shots: "shots",
  Render: "render",
  "AI Studio": "ai-studio",
};

const projectFallbackPaths = new Set([
  "/universe",
  "/characters",
  "/story",
  "/episodes",
  "/shots",
  "/render",
  "/ai-studio",
]);

function itemFromPath(pathname: string) {
  if (projectIdFromUniversePath(pathname) || pathname === "/universe") {
    return "Universe";
  }

  if (projectIdFromCharactersPath(pathname) || pathname === "/characters") {
    return "Characters";
  }

  if (projectIdFromStoryPath(pathname) || pathname === "/story") {
    return "Story";
  }

  if (projectIdFromEpisodesPath(pathname) || pathname === "/episodes") {
    return "Episodes";
  }

  if (projectIdFromShotsPath(pathname) || pathname === "/shots") {
    return "Shots";
  }

  if (projectIdFromRenderPath(pathname) || pathname === "/render") {
    return "Render";
  }

  if (projectIdFromAIStudioPath(pathname) || pathname === "/ai-studio") {
    return "AI Studio";
  }

  if (projectIdFromPath(pathname)) {
    return "Projects";
  }

  return routeMap[pathname] ?? "Dashboard";
}

export default function AppShell() {
  const [pathname, setPathname] = useState(() => window.location.pathname);
  const [activeItem, setActiveItem] = useState(() =>
    itemFromPath(window.location.pathname),
  );

  useEffect(() => {
    function handlePopState() {
      const nextPathname = window.location.pathname;
      setPathname(nextPathname);
      setActiveItem(itemFromPath(nextPathname));
    }

    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const storedProjectId =
    typeof window !== "undefined"
      ? (window.localStorage.getItem("rraw.activeProjectId") ||
         window.localStorage.getItem("activeProjectId") ||
         window.sessionStorage.getItem("rraw.activeProjectId") ||
         null)
      : null;

  const urlProjectId =
    projectIdFromPath(pathname) ??
    projectIdFromUniversePath(pathname) ??
    projectIdFromCharactersPath(pathname) ??
    projectIdFromStoryPath(pathname) ??
    projectIdFromEpisodesPath(pathname) ??
    projectIdFromShotsPath(pathname) ??
    projectIdFromRenderPath(pathname) ??
    projectIdFromAIStudioPath(pathname);

  const projectId =
    urlProjectId ?? (projectFallbackPaths.has(pathname) ? storedProjectId : null);

  useEffect(() => {
    if (projectId && typeof window !== "undefined") {
      window.localStorage.setItem("rraw.activeProjectId", projectId);
    }
  }, [projectId]);

  function handleSelect(item: string) {
    const nextPath = pathForItem[item];

    if (!nextPath) {
      return;
    }

    const currentProjectId = urlProjectId ?? storedProjectId;
    const slug = projectScopedSlugForItem[item];
    let resolvedPath = nextPath;

    if (slug) {
      if (currentProjectId) {
        resolvedPath = `/projects/${currentProjectId}/${slug}`;
      } else if (item !== "Render" && item !== "AI Studio") {
        resolvedPath = "/projects";
      }
    }

    if (resolvedPath && window.location.pathname !== resolvedPath) {
      window.history.pushState({}, "", resolvedPath);
      window.dispatchEvent(new PopStateEvent("popstate"));
    }

    setActiveItem(resolvedPath === "/projects" ? "Projects" : item);
  }

  const isUniverseRoute = Boolean(
    projectIdFromUniversePath(pathname) || pathname === "/universe",
  );
  const isCharactersRoute = Boolean(
    projectIdFromCharactersPath(pathname) || pathname === "/characters",
  );
  const isStoryRoute = Boolean(
    projectIdFromStoryPath(pathname) || pathname === "/story",
  );
  const isEpisodesRoute = Boolean(
    projectIdFromEpisodesPath(pathname) || pathname === "/episodes",
  );
  const isShotsRoute = Boolean(
    projectIdFromShotsPath(pathname) || pathname === "/shots",
  );
  const isRenderRoute = Boolean(
    projectIdFromRenderPath(pathname) || pathname === "/render",
  );
  const isAIStudioRoute = Boolean(
    projectIdFromAIStudioPath(pathname) || pathname === "/ai-studio",
  );

  return (
    <StudioLayout activeItem={activeItem} onSelect={handleSelect}>
      {isAIStudioRoute ? (
        projectId ? (
          <ProjectProvider projectId={projectId}>
            <AIStudioPage activeProjectId={projectId} />
          </ProjectProvider>
        ) : (
          <AIStudioPage activeProjectId={null} />
        )
      ) : isRenderRoute ? (
        projectId ? (
          <ProjectProvider projectId={projectId}>
            <RenderCenter />
          </ProjectProvider>
        ) : (
          <RenderCenter />
        )
      ) : projectId ? (
        <ProjectProvider projectId={projectId}>
          {isUniverseRoute ? (
            <UniversePage />
          ) : isCharactersRoute ? (
            <CharactersPage />
          ) : isStoryRoute ? (
            <StoryPage />
          ) : isEpisodesRoute ? (
            <EpisodesPage />
          ) : isShotsRoute ? (
            <ShotStudioPage />
          ) : (
            <ProjectWorkspacePage />
          )}
        </ProjectProvider>
      ) : activeItem === "Projects" || projectFallbackPaths.has(pathname) ? (
        <ProjectsPage />
      ) : (
        <DashboardPage />
      )}
    </StudioLayout>
  );
}
