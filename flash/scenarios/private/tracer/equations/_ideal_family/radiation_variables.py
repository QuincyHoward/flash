CLOSURE_VARS = [
    "eu0", "cto", "cot", "chy", "cra", "cdf", "cso",
    "cla", "chx", "cox",
    "ceu", "cii", "crr",
    "fxm", "fxe",
]

NATIVE_CHK_VARS = [
    "erad", "prad", "trad", "emis", "absr", "mgdc", "cond", "fllm",
]


def group_names(prefix: str, ngroups: int) -> list[str]:
    if len(prefix) != 1:
        raise ValueError(f"group variable prefix must be one character: {prefix}")
    return [f"{prefix}{g:02d}" for g in range(1, ngroups + 1)]


def radiation_group_vars(ngroups: int = 10) -> dict[str, list[str]]:
    return {
        "group_energy": [f"r{g:03d}" for g in range(1, ngroups + 1)],
        "group_flux": group_names("q", ngroups),
        "group_source": group_names("s", ngroups),
        "group_emission": group_names("e", ngroups),
        "group_absorption": group_names("a", ngroups),
        "group_diffusion": group_names("d", ngroups),
        "group_limiter": group_names("l", ngroups),
    }


def custom_chk_vars(ngroups: int = 10, with_closure: bool = True) -> list[str]:
    groups = radiation_group_vars(ngroups)
    out = []
    for key in ("group_flux", "group_source", "group_emission",
                "group_absorption", "group_diffusion", "group_limiter"):
        out.extend(groups[key])
    if with_closure:
        out.extend(CLOSURE_VARS)
    return out


def validate_names(names: list[str]) -> None:
    for name in names:
        if len(name) > 4:
            raise ValueError(f"FLASH variable name too long: {name}")
