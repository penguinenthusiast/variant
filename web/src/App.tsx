import { Route, Routes } from "react-router";
import Nav from "./components/Nav";
import ScrollToTop from "./components/ScrollToTop";
import SignInGate from "./components/SignIn";
import HowItWorksPage from "./screens/HowItWorksPage";
import ArchitecturePage from "./screens/ArchitecturePage";
import HomePage from "./screens/HomePage";
import IntakePage from "./screens/IntakePage";
import BriefPage from "./screens/BriefPage";
import { LibraryPage, QueuePage } from "./screens/ListPages";

export default function App() {
  return (
    <SignInGate>
      <ScrollToTop />
      <Nav />
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/cases/new" element={<IntakePage />} />
        <Route path="/briefs/:id" element={<BriefPage />} />
        <Route path="/cases" element={<LibraryPage />} />
        <Route path="/queue" element={<QueuePage />} />
        <Route path="/how-it-works" element={<HowItWorksPage />} />
        <Route path="/architecture" element={<ArchitecturePage />} />
        <Route path="*" element={<main id="main" className="wrap" style={{ padding: "64px 32px" }}><h1 className="serif">Not found</h1></main>} />
      </Routes>
    </SignInGate>
  );
}
