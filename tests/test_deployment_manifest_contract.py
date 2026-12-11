from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeploymentManifestContractTests(unittest.TestCase):
    def test_docker_image_is_non_root_persistent_and_port_consistent(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        compose = (ROOT / "compose.yaml").read_text()
        self.assertIn('org.opencontainers.image.version="6.2.0"', dockerfile)
        self.assertIn("USER nexus", dockerfile)
        self.assertIn("COPY --chown=nexus:nexus scripts ./scripts", dockerfile)
        self.assertIn('VOLUME ["/data"]', dockerfile)
        self.assertIn('"--port", "8000", "--workers", "1"', dockerfile)
        self.assertIn("127.0.0.1:8000/api/health", dockerfile)
        self.assertIn('image: nexus-ai:6.2.0', compose)
        self.assertIn('"${PORT:-8000}:8000"', compose)
        self.assertIn("nexus-data:/data", compose)

    def test_paid_models_are_disabled_by_default_in_all_deployment_manifests(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        compose = (ROOT / "compose.yaml").read_text()
        render = (ROOT / "render.yaml").read_text()
        self.assertIn("NEXUS_ALLOW_PAID_MODELS=false", dockerfile)
        self.assertIn('NEXUS_ALLOW_PAID_MODELS: "${NEXUS_ALLOW_PAID_MODELS:-false}"', compose)
        self.assertIn("key: NEXUS_ALLOW_PAID_MODELS\n        value: \"false\"", render)

    def test_render_uses_persistent_disk_and_single_worker(self):
        render = (ROOT / "render.yaml").read_text()
        self.assertIn("mountPath: /var/data", render)
        self.assertIn("NEXUS_DATA_DIR", render)
        self.assertIn("NEXUS_AUTH_DB", render)
        self.assertIn("NEXUS_DB_PATH", render)
        self.assertIn("--workers 1", render)
        self.assertIn("healthCheckPath: /api/health", render)
        self.assertIn("sync: false", render)


if __name__ == "__main__":
    unittest.main()
