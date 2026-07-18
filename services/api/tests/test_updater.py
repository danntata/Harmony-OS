from app.updater import PinState, Upstream, UpdateOutcome, apply_update


class OkDeployer:
    async def build(self, repo: Upstream, version: str) -> str:
        return f"img:{version}"

    async def smoke_test(self, image_tag: str) -> bool:
        return True

    async def deploy(self, repo: Upstream, image_tag: str) -> None:
        self.deployed = image_tag

    async def healthcheck(self, repo: Upstream) -> bool:
        return True

    async def rollback(self, repo: Upstream, image_tag: str) -> None:
        self.rolled_back = image_tag


class SmokeFailDeployer(OkDeployer):
    async def smoke_test(self, image_tag: str) -> bool:
        return False

    async def deploy(self, repo: Upstream, image_tag: str) -> None:  # must never run
        raise AssertionError("deploy must not run after smoke failure")


class HealthFailDeployer(OkDeployer):
    def __init__(self) -> None:
        self.rolled_back: str | None = None

    async def healthcheck(self, repo: Upstream) -> bool:
        return False


async def test_successful_update_advances_pin_and_keeps_two_images() -> None:
    pin = PinState(version="v1.0.0", image_tag="img:v1.0.0", known_good=["img:v0.9.0", "img:v1.0.0"])
    result = await apply_update(Upstream.VIBETRADING, "v1.1.0", deployer=OkDeployer(), pin=pin)

    assert result.outcome is UpdateOutcome.DEPLOYED
    assert pin.version == "v1.1.0"
    # Only the last 2 known-good images are retained.
    assert pin.known_good == ["img:v1.0.0", "img:v1.1.0"]


async def test_smoke_failure_aborts_without_deploy() -> None:
    pin = PinState(version="v1.0.0", known_good=["img:v1.0.0"])
    result = await apply_update(Upstream.FINCEPT, "v2.0.0", deployer=SmokeFailDeployer(), pin=pin)

    assert result.outcome is UpdateOutcome.SMOKE_FAILED
    assert pin.version == "v1.0.0"  # unchanged


async def test_healthcheck_failure_rolls_back() -> None:
    deployer = HealthFailDeployer()
    pin = PinState(version="v1.0.0", image_tag="img:v1.0.0", known_good=["img:v1.0.0"])
    result = await apply_update(Upstream.TRADINGAGENTS, "v0.3.0", deployer=deployer, pin=pin)

    assert result.outcome is UpdateOutcome.ROLLED_BACK
    assert deployer.rolled_back == "img:v1.0.0"
    assert pin.version == "v1.0.0"  # pin not advanced
