/* =====================================================================
   StatSparrOW: patch_changes.v1.js  (hand-maintained)
   What the newest season changed on each hero, from Blizzard's patch
   notes, in 5v5 only: pro matches and Ranked here are both 5v5, so the
   separate 6v6 numbers are left out. Read 2027-01-02:
   https://overwatch.blizzard.com/en-us/news/patch-notes/live/2026/12/
     2026-12-08  the season patch, 39 heroes
     2026-12-18  Junker Queen's Carnage (the rest of it is 6v6)
     2026-12-23  addendum to the season patch: Orisa's Javelin Spin

   heroes  id -> [[direction, what, change], …]. Direction is for the
           hero: "up" stronger, "down" weaker, "" mixed. "(perk)" marks
           a perk.
   added   a new hero's kit: [[name, what it does], …]
   Drawn by assets/js/app/patchchanges.js. When a new season starts,
   replace the whole file.
   ===================================================================== */
window.OWCS_PATCH_CHANGES = {
  patch: "2026-12-08",
  season: "Season 6",
  url: "https://overwatch.blizzard.com/en-us/news/patch-notes/live/2026/12/",
  added: {
    hudson: {
      abilities: [
        ["Interrogator", "Handgun that fires four shots at once"],
        ["Weatherproof", "Umbrella that blocks damage and knocks enemies back"],
        ["Roughhouse", "Forward dash that hits and slows"],
        ["High Line", "Grapple that swings him forward"],
        ["Stakeout", "Reveals enemies on the objective (passive)"],
        ["Lights Out", "Blinds enemies and speeds up his attacks and movement (ultimate)"],
      ],
      perks: [
        ["Storm Protection", "Weatherproof lasts 1 s longer (minor)"],
        ["Wiretap", "Health packs heal 30 more and reveal enemies who take them (minor)"],
        ["Static Recharge", "100 health becomes shields; Roughhouse restores 75 shields (major)"],
        ["Knockout", "Eliminations reset Roughhouse (major)"],
      ],
    },
  },
  heroes: {
    /* Tank */
    dmon: [["up", "Surging Strike cooldown", "6 → 5 s"], ["up", "Portable Fusion Repeater max spread", "1.75 → 1.6°"],
      ["up", "Portable Fusion Repeater spread recovery", "1 → 0.4 s"], ["up", "Portable Fusion Repeater recovery rate", "1 → 3° per s"]],
    dva: [["down", "Extended Boosters (perk) added time", "0.5 → 0.4 s"]],
    doomfist: [["down", "Hand Cannon ammo reload", "0.4 → 0.5 s"]],
    hazard: [["down", "Bonespur damage per pellet", "7.5 → 7"]],
    jq: [["down", "Carnage cooldown", "7 → 9 s"]],
    mauga: [["", "Armor moved to health", "150 → 125 armor, 425 → 450 health"], ["down", "Shots to ignite a tank", "10 → 15"]],
    orisa: [["down", "Javelin Spin first knockback", "18 → 12"]],
    rein: [["down", "Rocket Hammer knockback", "removed"]],
    hog: [["down", "Trash Compactor knockback, horizontal", "8 → 5"], ["down", "Trash Compactor knockback, vertical", "7 → 4"]],
    sigma: [["down", "Hyperspheres knockback", "removed"]],
    winston: [["down", "Barrier Projector cooldown", "10 → 11 s"], ["down", "Barrier Projector health", "650 → 625"],
      ["down", "Electric Charge (perk) speed per target", "10 → 7%"]],
    ball: [["up", "Piledriver cooldown", "8 → 7 s"], ["down", "Adaptive Barrier (perk)", "removed"],
      ["", "Steamroller (perk) bonus damage to tanks", "100 → 125%, now major"], ["", "Pack Rat (perk), health packs heal 100 more", "new"]],
    zarya: [["down", "Spotter (perk) speed", "20 → 15%"]],
    /* Damage */
    anran: [["down", "Short Fuse (perk) cooldown cut", "1.5 → 1 s"], ["down", "Vermillion Ascent vertical knockback", "10 → 6"]],
    ashe: [["down", "Coach Gun enemy knockback", "20 → 16"]],
    cass: [["", "Giddy Up (perk) speed", "60 → 45%, lasts 1.5 → 2 s"]],
    echo: [["down", "Focused Rush (perk) speed", "25 → 20%"]],
    emre: [["down", "Enhanced Agility (perk) speed", "20 → 15%"], ["down", "Override Protocol heavy round knockback", "8 → 5"]],
    freja: [["down", "Take Aim explosion knockback", "removed"]],
    junkrat: [["down", "Frag Launcher knockback, horizontal", "5 → 4"], ["down", "Frag Launcher knockback, vertical", "8 → 5"]],
    mei: [["down", "Glacial Propulsion (perk) cooldown", "10 → 12 s"], ["down", "Skating Rink (perk) speed", "25 → 20%"]],
    reaper: [["down", "Dire Triggers recovery", "0.5 → 0.65 s"], ["down", "Trigger Finger (perk) Dire Triggers reset on reload", "removed"],
      ["down", "Lingering Wraith (perk) speed", "30 → 20%"]],
    shion: [["up", "Kira Pistols damage", "35 → 38"], ["down", "Joyride knockback, horizontal", "8 → 6"],
      ["down", "Joyride knockback, vertical", "6 → 4"]],
    sierra: [["down", "Full Flight (perk) grapple range", "25 → 20%"]],
    sojourn: [["down", "Dual Thrusters (perk) Power Slide cooldown", "+2 s"]],
    soldier: [["", "Full Stride (perk) speed", "25 → 20%, top speed in 2 → 1.5 s"]],
    torb: [["down", "Hammer Time (perk) speed", "20 → 15%"]],
    venture: [["down", "SMART Excavator explosion knockback", "removed"], ["down", "Burrow horizontal knockback", "5 → 3"],
      ["down", "Deep Burrow (perk) added distance", "75 → 50%"]],
    /* Support */
    ana: [["down", "Headhunter (perk) critical hits", "scoped shots only"], ["down", "Speed Serum (perk) speed", "30 → 25%"]],
    brig: [["down", "Repair Pack cooldown", "5 → 6 s"], ["down", "Inspiring Strike (perk) speed", "30 → 25%"]],
    doctrine: [["up", "Eternal Scepter damage", "55 → 60"], ["up", "Shrouded Momentum cooldown", "10 → 8 s"],
      ["down", "Shrouded Momentum damage reduction", "40 → 30%"], ["down", "Shrouded Momentum duration", "1.75 → 1.5 s"],
      ["down", "Deliverance max overhealth", "150 → 100"], ["down", "Deliverance range", "12 → 10 m"],
      ["", "Transfusion (perk) cooldown from damage", "+33%, none from healing"]],
    illari: [["down", "Solar Rifle healing per second", "115 → 100"]],
    jetcat: [["down", "Ulterior Motive (perk) fuel conversion", "15 → 12%"]],
    juno: [["down", "Pulsar Torpedoes lock-on", "0.35 → 0.5 s"]],
    kiriko: [["down", "Foxtrot (perk) speed", "30 → 25%"]],
    lw: [["down", "Dashing Escape (perk) distance", "30 → 20%"]],
    mercy: [["down", "Winged Reach (perk) range", "30 → 20%"]],
    mizuki: [["down", "Quickstep (perk) speed", "20 → 15%"]],
    moira: [["down", "Fade cooldown", "6 → 7 s"]],
    sombra: [["up", "Hotfix healing per second", "25 → 30"]],
    wuyang: [["down", "Xuanwu Staff explosion knockback", "removed"]],
  },
};
