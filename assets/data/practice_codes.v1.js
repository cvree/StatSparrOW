/* Workshop codes on the Practice page. Kept by hand; each entry was read off
   its own page, https://workshop.codes/<code>, on `checked`.

   `rate` is only for a code with a difficulty its creator numbers, so there is
   something to place a rank on. No code and no site publishes scores by rank:
   `cuts` splits the creator's own scale evenly over the nine ranks, and the
   page calls the result an estimate. Replace `cuts` once there are real scores.
     VAXTA  level 30 is maximum difficulty
     VERYD  level 20 is the highest its page describes (58% on target)
     NADDS  difficulty 20, bots never stop moving */
window.OWCS_PRACTICE = {
  checked: "2026-12-27",
  ranks: ["Bronze", "Silver", "Gold", "Platinum", "Emerald", "Diamond", "Master", "Grandmaster", "Champion"],
  codes: [
    { code: "VAXTA", name: "Aim training and warm up", by: "Seita", updated: "2026-02", tags: ["tracking", "flicks"],
      what: "Kill moving bots before the clock runs out while you dodge what they throw.",
      rate: { label: "Best level", mode: "Challenge mode", unit: "level", cuts: [1, 5, 8, 12, 16, 19, 23, 26, 30] } },
    { code: "VERYD", name: "Tracking", by: "Seita", updated: "2024-07", tags: ["tracking"],
      what: "Keep your crosshair on a moving sphere without strafing in a pattern.",
      rate: { label: "Best level", unit: "level", cuts: [1, 3, 6, 8, 11, 13, 15, 18, 20] } },
    { code: "NADDS", name: "Flicking", by: "Seita", updated: "2024-06", tags: ["flicks"],
      what: "Hit bots as they peek. They stand still for less time as you improve.",
      rate: { label: "Top difficulty", unit: "level", max: 20, cuts: [1, 3, 6, 8, 11, 13, 15, 18, 20] } },

    { code: "AA5QQ", name: "Aim Training Labs", by: "mitsiee", updated: "2026-02", tags: ["flicks", "tracking"],
      what: "60-second rounds of targets in front of you, in a grid, all around you or strafing." },
    { code: "6CWE1", name: "OW Flick Lab", by: "Ġarryy", updated: "2026-12", tags: ["flicks"],
      what: "Flicks onto spheres, hero models and long-range targets." },
    { code: "WA18P", name: "Whack-a-Mole", by: "D4iChiN", updated: "2025-11", tags: ["flicks"],
      what: "Shoot bots as they pop out of the ground. Shrink them for precise aim." },
    { code: "DRF46", name: "Tassadar Aim Trainer", by: "Tassadar", updated: "2026-10", tags: ["tracking", "projectiles"],
      what: "Bots that move and use abilities like players, for damage, healing and leading shots." },
    { code: "JPYHG", name: "ioStux DPO Aim Trainer", by: "ioStux", updated: "2023-03", tags: ["tracking", "flicks"],
      what: "A warm up that speeds up as you do well." },
    { code: "TKBR3", name: "Aerial Aim Trainer", by: "Giacomand", updated: "2026-06", tags: ["projectiles"],
      what: "Projectile shots on bots flying through the air." },
    { code: "MWD5A", name: "Junkrat Aim Practice", by: "Hotbar", updated: "2026-10", tags: ["projectiles", "abilities"], heroes: ["junkrat"],
      what: "Grenades on moving, falling and flying targets." },
    { code: "9WNGS", name: "Sleep, Rock, Hook and Javelin", by: "-lysine", updated: "2026-08", tags: ["abilities", "projectiles"],
      heroes: ["ana", "sigma", "hog", "orisa"],
      what: "Sleep or stun enemies before they kill you. One point for each." },
    { code: "2APYB", name: "Genji Blade Trainer", by: "DirtyConcept", updated: "2026-03", tags: ["abilities"], heroes: ["genji"],
      what: "Dragonblade, level by level." },
    { code: "40SEK", name: "Mercy Self Practice", by: "Szomti", updated: "2025-03", tags: ["abilities", "movement"], heroes: ["mercy"],
      what: "Place bots on any team map, alive or dead, and save spots to return to." },
    { code: "KVKKR", name: "Lúcio Surf", by: "duckling_2728", updated: "2025-03", tags: ["movement"], heroes: ["lucio"],
      what: "Wall ride a race course without touching the ground." },
    { code: "3N0R2", name: "Jetpack Cat Racing", by: "Jeshaal", updated: "2026-12", tags: ["movement"], heroes: ["jetcat"],
      what: "Fly through the rings for the best time in the lobby." },
    { code: "TXCXX", name: "1v1 Arena", by: "Seita", updated: "2026-10", tags: ["duels"],
      what: "Duels with a new hero after each death, against a friend or a bot." },
    { code: "JZ1H5", name: "Ana Paintball", by: "thenickm2", updated: "2024-11", tags: ["duels", "flicks"], heroes: ["ana"],
      what: "Ana free-for-all with no hard scoping, for two to eight players." },
  ],
};
