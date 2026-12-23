import json
import re
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, OWL, RDFS, XSD

g = Graph()
g.parse("Ontology_MarvelRivalsFilledWithCountersAdvantages.rdf", format="xml")
NS = Namespace("http://www.semanticweb.org/eviljellyfish/ontologies/2026/11/untitled-ontology-16#")

GLOBAL_TYPES = {
    "Poke" : NS.Poke,
    "Offtank" : NS.Offtank,
    "Tank" : NS.Tank,
    "DamageDealer" : NS.DamageDealer,
    "Zonner" : NS.Zonner,
    "Bruiser" : NS.Bruiser,
    "Buffer" : NS.Buffer,
    "Dive" : NS.Dive,
    "Healer" : NS.Healer,
    "Sniper" : NS.Sniper,
    "Vanguard" : NS.VanguardCharacter,
    "Duelist" : NS.DuelistCharacter,
    "Strategist" : NS.StrategistCharacter,
    "ShieldBarrier": NS.ShieldBarrier,
    "DamageReceiveReduction": NS.DamageReceiveReduction,
    "Cleanse": NS.Cleanse,
    "Accelerate": NS.Accelerate,
    "Unstoppable": NS.Unstoppable,
    "DamageDealtReduction": NS.DamageDealtReduction,
    "Blind": NS.Blind,
    "Slow": NS.Slow,
    "HealReduction": NS.HealReduction,
    "DamageSummon": NS.DamageSummon,
    "Clone": NS.Clone,
    "BlockingSummon": NS.BlockingSummon,
    "FormChange": NS.FormChange,
    "Knockdown": NS.Knockdown,
    "Knockback": NS.Knockback,
    "Immobilize": NS.Immobilize,
    "Launch": NS.Launch,
    "Pull": NS.Pull,
    "Push": NS.Push,
    "Throw": NS.Throw,
    "Flight": NS.Flight,
    "Untargetable": NS.Untargetable,
    "Teleport": NS.Teleport,
    "Dash": NS.Dash,
    "BurstHeal": NS.BurstHeal,
    "Revive": NS.Revive,
    "BonusHealth": NS.BonusHealth,
    "PeriodicalHeal": NS.PeriodicalHeal,
    "DamageOverTime": NS.DamageOverTime,
    "Buff": NS.Buff,
    "Control": NS.Control,
    "Debuff": NS.Debuff,
    "Escape": NS.Escape,
    "Heal": NS.Heal,
    "TargetEnemy": NS.TargetEnemy,
    "TargetAlly": NS.TargetAlly,
    "TargetSelf": NS.TargetSelf,
    "TargetGround": NS.TargetGround,
    "NoTarget": NS.NoTarget,
    "GroundMovement" : NS.GroundMovement,
    "FlyMovement" : NS.FlyMovement,
    "melee" : NS.Melee,
    "hitscan" : NS.Hitscan,
    "projectile" : NS.Projectile,
    "chokepoint" : NS.Chokepoint,
    "highGround" : NS.HighGround,
    "pit" : NS.Pit,
    "openArea" : NS.OpenArea,
    "flankRoutes" : NS.FlankRoutes,
    "coverDense" : NS.CoverDense,
    "steepIncline" : NS.SteepIncline,
    "dynamicGeometry" : NS.DynamicGeometry,
    "teleporters" : NS.Teleporters,
    "mapScanMechanic" : NS.MapScanMechanic,
    "tightCorners" : NS.TightCorners,
    "blindSpots" : NS.BlindSpots,
    "crossfireAngles" : NS.CrossfireAngles,
    "longSightlines" : NS.LongSightlines
}

MOVEMENT_TYPES = {
    "GroundMovement" : NS.GroundMovement,
    "FlyMovement" : NS.FlyMovement,
}

ATTACK_TYPES = {
    "melee" : NS.Melee,
    "hitscan" : NS.Hitscan,
    "projectile" : NS.Projectile,
}

TARGET_TYPES = {
    "TargetEnemy" : NS.TargetEnemy,
    "TargetAlly" : NS.TargetAlly,
    "TargetSelf" : NS.TargetSelf,
    "TargetGround" : NS.TargetGround,
    "NoTarget" : NS.NoTarget,
}

ABILITY_MECHANICS = {
    "ShieldBarrier": NS.ShieldBarrier,
    "DamageReceiveReduction": NS.DamageReceiveReduction,
    "Cleanse": NS.Cleanse,
    "Accelerate": NS.Accelerate,
    "Unstoppable": NS.Unstoppable,
    "DamageDealtReduction": NS.DamageDealtReduction,
    "Blind": NS.Blind,
    "Slow": NS.Slow,
    "HealReduction": NS.HealReduction,
    "DamageSummon": NS.DamageSummon,
    "Clone": NS.Clone,
    "BlockingSummon": NS.BlockingSummon,
    "FormChange": NS.FormChange,
    "Knockdown": NS.Knockdown,
    "Knockback": NS.Knockback,
    "Immobilize": NS.Immobilize,
    "Launch": NS.Launch,
    "Pull": NS.Pull,
    "Push": NS.Push,
    "Throw": NS.Throw,
    "Flight": NS.Flight,
    "Untargetable": NS.Untargetable,
    "Teleport": NS.Teleport,
    "Dash": NS.Dash,
    "BurstHeal": NS.BurstHeal,
    "Revive": NS.Revive,
    "BonusHealth": NS.BonusHealth,
    "PeriodicalHeal": NS.PeriodicalHeal,
    "DamageOverTime": NS.DamageOverTime,
}

ROLES = {
    "Vanguard" : NS.VanguardCharacter,
    "Duelist" : NS.DuelistCharacter,
    "Strategist" : NS.StrategistCharacter,
}

PLAYSTYLES_TYPES = {
    "Poke" : NS.Poke,
    "Offtank" : NS.Offtank,
    "Tank" : NS.Tank,
    "DamageDealer" : NS.DamageDealer,
    "Zonner" : NS.Zonner,
    "Bruiser" : NS.Bruiser,
    "Buffer" : NS.Buffer,
    "Dive" : NS.Dive,
    "Healer" : NS.Healer,
    "Sniper" : NS.Sniper,
}

HERO_PROPERTIES = {
    "health" : NS.hasHealth,
    "movementSpeed" : NS.hasMovementSpeed,
    "ammo" : NS.hasAmmo,
    "reloadTime" : NS.hasReloadTime,
    "movementType" : NS.hasMovementType,
    "attackType" : NS.hasAttackType,
    "playstyle" : NS.hasPlaystyle,
    "difficulty" : NS.hasDifficulty,
    "attackInterval" : NS.hasFiringInterval,
    "role" : NS.hasRole,
    "maxBonusHealth" : NS.hasMaxBonusHealth,
    "projectileSpeed" : NS.hasProjectileSpeed,
    "headshotMultiplier" : NS.hasHeadshotMultiplier,
    "ultimateEnergyCost" : NS.hasUltimateEnergyCost,
}

ABILITY_PROPERTIES = {
    "abilityKey": NS.hasAbilityKey,
    "isUltimate": NS.isUltimate,
    "charges": NS.hasAbilityCharges,
    "cooldown": NS.hasCooldown,
    "castTime": NS.hasCastTime,
    "duration": NS.hasDuration,
    "ccDuration": NS.hasCcDuration,
    "distance": NS.hasDistance,
    "radius": NS.hasRadius,
    "damage": NS.hasDamage,
    "heal": NS.hasHeal,
    "shieldHealth": NS.hasShieldHealth,
    "targetType": NS.hasTargeting,
}

ABILITY_KEYS = {
    "LMB" : "1",
    "RMB" : "2",
    "LShift" : "3",
    "E" : "4",
    "F" : "5",
    "Q" : "U",
}

ADVANTAGES = {
    "ShieldBarrier": [
        "Poke", "Sniper", "Healer", "Buffer", "hitscan", "projectile",
        "DamageSummon", "chokepoint", "longSightlines", "highGround"
    ],
    "DamageReceiveReduction": [
        "Tank", "Offtank", "Bruiser", "Dive", "melee", "BurstHeal",
        "PeriodicalHeal", "BonusHealth", "chokepoint", "tightCorners"
    ],
    "Cleanse": [
        "Dive", "Bruiser", "Tank", "Offtank", "Accelerate", "Dash",
        "Unstoppable", "chokepoint", "openArea"
    ],
    "Unstoppable": [
        "Dive", "Bruiser", "Tank", "melee", "Accelerate", "Dash",
        "Launch", "Throw", "chokepoint", "tightCorners"
    ],
    "BonusHealth": [
        "Dive", "Bruiser", "Tank", "Offtank", "Buffer", "melee",
        "DamageReceiveReduction", "tightCorners", "coverDense"
    ],
    "DamageDealtReduction": [
        "Tank", "Offtank", "Bruiser", "Zonner", "melee", "chokepoint",
        "tightCorners", "coverDense"
    ],
    "Blind": [
        "Dive", "Bruiser", "melee", "Sniper", "flankRoutes", "tightCorners",
        "blindSpots", "chokepoint"
    ],
    "Slow": [
        "Poke", "Sniper", "projectile", "Zonner", "DamageSummon", "DamageOverTime",
        "chokepoint", "openArea", "longSightlines"
    ],
    "HealReduction": [
        "Dive", "DamageDealer", "BurstHeal", "Poke", "hitscan", "projectile",
        "chokepoint", "crossfireAngles"
    ],
    "Knockdown": [
        "Sniper", "hitscan", "projectile", "DamageDealer", "Dive", "Bruiser",
        "chokepoint", "openArea", "pit"
    ],
    "Knockback": [
        "Zonner", "Tank", "Offtank", "Poke", "Sniper", "pit",
        "chokepoint", "highGround", "steepIncline"
    ],
    "Immobilize": [
        "Sniper", "hitscan", "projectile", "DamageDealer", "DamageOverTime",
        "TargetGround", "chokepoint", "openArea", "crossfireAngles"
    ],
    "Launch": [
        "hitscan", "Sniper", "projectile", "DamageDealer", "Pull", "Knockdown",
        "pit", "openArea", "highGround"
    ],
    "Pull": [
        "melee", "Bruiser", "Tank", "Zonner", "DamageOverTime", "TargetGround",
        "pit", "highGround", "chokepoint", "crossfireAngles"
    ],
    "Push": [
        "Zonner", "Tank", "Offtank", "Poke", "pit", "chokepoint",
        "highGround", "steepIncline"
    ],
    "Throw": [
        "Bruiser", "Tank", "melee", "DamageDealer", "pit", "highGround",
        "chokepoint", "crossfireAngles"
    ],
    "DamageSummon": [
        "Zonner", "ShieldBarrier", "BlockingSummon", "Slow", "Immobilize",
        "chokepoint", "tightCorners", "blindSpots", "crossfireAngles"
    ],
    "Clone": [
        "Dive", "Bruiser", "Buffer", "TargetEnemy", "flankRoutes", "coverDense",
        "blindSpots", "tightCorners"
    ],
    "BlockingSummon": [
        "Zonner", "Poke", "Sniper", "Healer", "DamageSummon", "chokepoint",
        "tightCorners", "highGround"
    ],
    "FormChange": [
        "Dive", "Bruiser", "Buffer", "HealReduction", "DamageReceiveReduction",
        "flankRoutes", "coverDense", "dynamicGeometry"
    ],
    "Accelerate": [
        "Dive", "Bruiser", "melee", "Tank", "Offtank", "Cleanse",
        "flankRoutes", "openArea", "chokepoint"
    ],
    "Flight": [
        "Poke", "Sniper", "projectile", "Zonner", "Buffer", "highGround",
        "openArea", "steepIncline", "dynamicGeometry"
    ],
    "Untargetable": [
        "Dive", "Bruiser", "melee", "Teleport", "Dash", "flankRoutes",
        "tightCorners", "blindSpots"
    ],
    "Teleport": [
        "Dive", "Bruiser", "Sniper", "melee", "Untargetable", "highGround",
        "flankRoutes", "dynamicGeometry", "blindSpots"
    ],
    "Dash": [
        "Dive", "Bruiser", "melee", "DamageDealer", "flankRoutes", "coverDense",
        "tightCorners", "steepIncline"
    ],
    "GroundMovement": [
        "Accelerate", "Dash", "ShieldBarrier", "Buffer", "chokepoint",
        "coverDense", "flankRoutes", "teleporters"
    ],
    "FlyMovement": [
        "Poke", "Sniper", "projectile", "Zonner", "highGround", "openArea",
        "steepIncline", "dynamicGeometry"
    ],
    "BurstHeal": [
        "Tank", "Offtank", "Bruiser", "Dive", "DamageReceiveReduction",
        "chokepoint", "coverDense", "tightCorners"
    ],
    "Revive": [
        "Tank", "Offtank", "DamageDealer", "Sniper", "ShieldBarrier",
        "coverDense", "highGround", "blindSpots"
    ],
    "PeriodicalHeal": [
        "Poke", "Offtank", "Bruiser", "Buffer", "BonusHealth", "coverDense",
        "chokepoint", "longSightlines"
    ],
    "DamageOverTime": [
        "Zonner", "Slow", "Immobilize", "Pull", "DamageSummon", "chokepoint",
        "tightCorners", "coverDense"
    ],
    "Poke": [
        "ShieldBarrier", "BlockingSummon", "Slow", "Knockback", "hitscan",
        "projectile", "longSightlines", "highGround", "chokepoint", "openArea"
    ],
    "Offtank": [
        "Dive", "Bruiser", "Buffer", "PeriodicalHeal", "BonusHealth",
        "flankRoutes", "highGround", "coverDense"
    ],
    "Tank": [
        "BurstHeal", "Buffer", "ShieldBarrier", "DamageReceiveReduction",
        "Zonner", "chokepoint", "tightCorners", "coverDense"
    ],
    "DamageDealer": [
        "Buffer", "ShieldBarrier", "Immobilize", "Knockdown", "HealReduction",
        "highGround", "crossfireAngles", "longSightlines"
    ],
    "Zonner": [
        "DamageSummon", "BlockingSummon", "Slow", "DamageOverTime", "Knockback",
        "chokepoint", "tightCorners", "highGround", "pit"
    ],
    "Bruiser": [
        "Accelerate", "BurstHeal", "BonusHealth", "Cleanse", "Pull", "melee",
        "tightCorners", "flankRoutes", "coverDense"
    ],
    "Buffer": [
        "Dive", "Bruiser", "DamageDealer", "Tank", "hitscan", "highGround",
        "coverDense", "chokepoint"
    ],
    "Dive": [
        "Accelerate", "Dash", "Teleport", "Untargetable", "BonusHealth",
        "Cleanse", "flankRoutes", "highGround", "blindSpots", "teleporters"
    ],
    "Healer": [
        "ShieldBarrier", "BlockingSummon", "Tank", "Peel", "Knockback",
        "coverDense", "highGround", "longSightlines"
    ],
    "Sniper": [
        "ShieldBarrier", "Immobilize", "Knockdown", "Slow", "hitscan",
        "highGround", "longSightlines", "openArea", "crossfireAngles"
    ],
    "melee": [
        "Accelerate", "Dash", "Teleport", "Pull", "Unstoppable", "BonusHealth",
        "tightCorners", "flankRoutes", "coverDense", "blindSpots"
    ],
    "hitscan": [
        "Sniper", "Poke", "ShieldBarrier", "Immobilize", "Knockdown",
        "highGround", "longSightlines", "openArea", "crossfireAngles"
    ],
    "projectile": [
        "Zonner", "Poke", "Slow", "Immobilize", "Flight", "chokepoint",
        "tightCorners", "highGround"
    ],
    "TargetEnemy": [
        "Slow", "Immobilize", "Knockdown", "mapScanMechanic", "openArea",
        "longSightlines", "highGround"
    ],
    "TargetAlly": [
        "Dive", "Tank", "Bruiser", "Buffer", "mapScanMechanic", "openArea",
        "longSightlines", "highGround"
    ],
    "TargetSelf": [
        "Dive", "Bruiser", "Tank", "Cleanse", "Unstoppable", "flankRoutes",
        "tightCorners"
    ],
    "TargetGround": [
        "Immobilize", "Slow", "Pull", "Zonner", "Flight", "highGround",
        "chokepoint", "tightCorners"
    ],
    "NoTarget": [
        "Dive", "Bruiser", "melee", "Accelerate", "Pull", "chokepoint",
        "tightCorners", "blindSpots"
    ]
}

DISADVANTAGES = {
    "ShieldBarrier": [
        "melee", "Knockback", "Pull", "Push", "Throw", "Dive", "Bruiser",
        "DamageOverTime", "flankRoutes", "crossfireAngles", "highGround", "pit"
    ],
    "DamageReceiveReduction": [
        "Knockdown", "Immobilize", "Launch", "HealReduction", "DamageOverTime",
        "BurstHeal", "Zonner", "pit"
    ],
    "Cleanse": [
        "DamageOverTime", "Immobilize", "Knockdown", "Launch", "BurstHeal",
        "DamageDealer", "hitscan"
    ],
    "Unstoppable": [
        "BlockingSummon", "DamageSummon", "ShieldBarrier", "BurstHeal", "Accelerate",
        "Dash", "Teleport", "Zonner", "chokepoint", "highGround", "dynamicGeometry"
    ],
    "BonusHealth": [
        "HealReduction", "DamageDealer", "Sniper", "hitscan", "DamageOverTime",
        "crossfireAngles"
    ],
    "DamageDealtReduction": [
        "Cleanse", "Unstoppable", "ShieldBarrier", "Untargetable", "Teleport",
        "BurstHeal", "coverDense"
    ],
    "Blind": [
        "Cleanse", "Unstoppable", "ShieldBarrier", "Untargetable", "Dash",
        "Teleport", "DamageSummon", "NoTarget", "coverDense", "tightCorners"
    ],
    "Slow": [
        "Cleanse", "Unstoppable", "Accelerate", "Dash", "Teleport", "Flight",
        "FlyMovement", "ShieldBarrier", "teleporters"
    ],
    "HealReduction": [
        "Cleanse", "Unstoppable", "ShieldBarrier", "BonusHealth", "Untargetable",
        "DamageReceiveReduction", "coverDense"
    ],
    "Knockdown": [
        "Unstoppable", "Cleanse", "ShieldBarrier", "Untargetable", "highGround",
        "coverDense"
    ],
    "Knockback": [
        "Unstoppable", "ShieldBarrier", "Dash", "Teleport", "Flight", "FlyMovement",
        "Pull", "tightCorners", "coverDense"
    ],
    "Immobilize": [
        "Cleanse", "Unstoppable", "ShieldBarrier", "Untargetable", "BlockingSummon",
        "coverDense"
    ],
    "Launch": [
        "Unstoppable", "ShieldBarrier", "Untargetable", "Flight", "FlyMovement",
        "Dash", "Teleport"
    ],
    "Pull": [
        "Unstoppable", "ShieldBarrier", "BlockingSummon", "Dash", "Teleport",
        "Knockback", "coverDense", "tightCorners"
    ],
    "Push": [
        "Unstoppable", "ShieldBarrier", "Dash", "Teleport", "Flight", "FlyMovement",
        "coverDense"
    ],
    "Throw": [
        "Unstoppable", "ShieldBarrier", "Untargetable", "Flight", "FlyMovement",
        "Dash", "Teleport"
    ],
    "DamageSummon": [
        "hitscan", "Sniper", "Poke", "Zonner", "DamageOverTime", "Knockback",
        "longSightlines", "openArea"
    ],
    "Clone": [
        "Zonner", "DamageOverTime", "NoTarget", "TargetGround", "mapScanMechanic",
        "openArea"
    ],
    "BlockingSummon": [
        "Flight", "FlyMovement", "Teleport", "Launch", "Knockdown", "DamageDealer",
        "highGround", "flankRoutes"
    ],
    "FormChange": [
        "Immobilize", "Knockdown", "Launch", "HealReduction", "Sniper",
        "hitscan", "openArea"
    ],
    "Accelerate": [
        "Slow", "Immobilize", "Knockdown", "Pull", "BlockingSummon", "Zonner",
        "hitscan", "chokepoint", "tightCorners"
    ],
    "Flight": [
        "hitscan", "Sniper", "Knockdown", "Pull", "Immobilize", "Poke",
        "openArea", "longSightlines"
    ],
    "Untargetable": [
        "Zonner", "BlockingSummon", "DamageOverTime", "TargetGround", "NoTarget",
        "chokepoint", "tightCorners"
    ],
    "Teleport": [
        "Immobilize", "Knockdown", "Zonner", "BlockingSummon", "mapScanMechanic",
        "openArea", "longSightlines"
    ],
    "Dash": [
        "Immobilize", "Knockdown", "Slow", "BlockingSummon", "Pull", "Zonner",
        "chokepoint", "tightCorners"
    ],
    "GroundMovement": [
        "Slow", "Immobilize", "Knockback", "Pull", "Push", "Launch", "Throw",
        "BlockingSummon", "Zonner", "highGround", "pit", "chokepoint", "steepIncline"
    ],
    "FlyMovement": [
        "hitscan", "Sniper", "Knockdown", "Pull", "Immobilize", "Poke",
        "openArea", "longSightlines"
    ],
    "BurstHeal": [
        "HealReduction", "Immobilize", "Knockdown", "Pull", "Sniper", "Dive",
        "BlockingSummon", "crossfireAngles"
    ],
    "Revive": [
        "Dive", "Zonner", "Knockdown", "Immobilize", "Pull", "BlockingSummon",
        "flankRoutes", "mapScanMechanic", "openArea"
    ],
    "PeriodicalHeal": [
        "HealReduction", "Sniper", "DamageDealer", "Dive", "Pull", "Launch",
        "crossfireAngles"
    ],
    "DamageOverTime": [
        "Cleanse", "BurstHeal", "PeriodicalHeal", "BonusHealth", "Untargetable",
        "DamageReceiveReduction", "teleporters"
    ],
    "Poke": [
        "Dive", "ShieldBarrier", "Teleport", "Dash", "Accelerate", "BlockingSummon",
        "coverDense", "flankRoutes", "tightCorners", "blindSpots"
    ],
    "Offtank": [
        "HealReduction", "Zonner", "Slow", "DamageOverTime", "Sniper", "Tank",
        "longSightlines", "openArea"
    ],
    "Tank": [
        "HealReduction", "DamageOverTime", "Knockback", "Pull", "Launch", "Throw",
        "Zonner", "Flight", "pit", "crossfireAngles", "highGround"
    ],
    "DamageDealer": [
        "ShieldBarrier", "DamageDealtReduction", "Blind", "Immobilize", "Knockdown",
        "Dive", "Tank", "coverDense", "tightCorners"
    ],
    "Zonner": [
        "Dive", "Teleport", "Flight", "FlyMovement", "Unstoppable", "Sniper",
        "flankRoutes", "highGround", "openArea", "teleporters"
    ],
    "Bruiser": [
        "Slow", "Knockback", "Push", "Zonner", "Flight", "FlyMovement", "Sniper",
        "longSightlines", "highGround", "openArea"
    ],
    "Buffer": [
        "Dive", "Sniper", "Pull", "Launch", "HealReduction", "flankRoutes",
        "crossfireAngles", "blindSpots"
    ],
    "Dive": [
        "Immobilize", "Knockdown", "Knockback", "Pull", "Zonner", "BlockingSummon",
        "ShieldBarrier", "BurstHeal", "chokepoint", "openArea", "mapScanMechanic"
    ],
    "Healer": [
        "Dive", "Sniper", "HealReduction", "Pull", "Immobilize", "Knockdown",
        "flankRoutes", "crossfireAngles", "blindSpots"
    ],
    "Sniper": [
        "Dive", "ShieldBarrier", "Teleport", "Dash", "BlockingSummon", "Blind",
        "coverDense", "flankRoutes", "tightCorners", "blindSpots", "dynamicGeometry"
    ],
    "melee": [
        "Flight", "FlyMovement", "Slow", "Knockback", "Push", "Dash", "Teleport",
        "Zonner", "highGround", "openArea", "longSightlines", "steepIncline"
    ],
    "hitscan": [
        "ShieldBarrier", "BlockingSummon", "Blind", "Untargetable", "Dive",
        "coverDense", "tightCorners", "blindSpots", "dynamicGeometry"
    ],
    "projectile": [
        "Accelerate", "Dash", "Teleport", "Flight", "FlyMovement", "ShieldBarrier",
        "BlockingSummon", "openArea", "longSightlines"
    ],
    "TargetEnemy": [
        "Untargetable", "ShieldBarrier", "BlockingSummon", "Blind", "Clone",
        "coverDense", "tightCorners", "blindSpots"
    ],
    "TargetAlly": [
        "BlockingSummon", "Pull", "Launch", "Knockback", "HealReduction",
        "crossfireAngles", "coverDense"
    ],
    "TargetSelf": [
        "Immobilize", "Knockdown", "HealReduction", "DamageDealtReduction",
        "crossfireAngles"
    ],
    "TargetGround": [
        "Flight", "FlyMovement", "Dash", "Teleport", "Launch", "Accelerate",
        "highGround", "steepIncline"
    ],
    "NoTarget": [
        "ShieldBarrier", "BlockingSummon", "Untargetable", "Dash", "Teleport",
        "coverDense", "openArea"
    ]
}

def create_uri(prefix: str, value: str) -> URIRef:
    clean = re.sub(r'[^a-zA-Z0-9_]', '_', value.strip())
    clean = re.sub(r'_+', '_', clean).strip('_')
    return NS[f"{prefix}_{clean}"]

with open("../rawdata/json/allHeroes.json", "r", encoding="utf-8") as f:
    allHeroes = json.load(f)

for hero in allHeroes:
    hero_name = hero.get("heroName")
    hero_uri = create_uri("Char", hero_name)
    # print(f"{hero_uri}\n")
    g.add((hero_uri, RDF.type, OWL.NamedIndividual))
    g.add((hero_uri, RDF.type, ROLES[hero.get("role")]))
    g.add((hero_uri, RDF.type, NS.Character))
    g.add((hero_uri, RDFS.label, Literal(hero_name, lang="en")))
    g.add((hero_uri, HERO_PROPERTIES["movementSpeed"], Literal(float(hero.get("movementSpeed")), datatype=XSD.float)))
    g.add((hero_uri, HERO_PROPERTIES["ammo"], Literal(int(hero.get("ammo")), datatype=XSD.integer)))
    g.add((hero_uri, HERO_PROPERTIES["reloadTime"], Literal(float(hero.get("reloadTime")), datatype=XSD.float)))
    g.add((hero_uri, HERO_PROPERTIES["movementType"], MOVEMENT_TYPES[hero.get("movementType")]))
    # for items_list in DISADVANTAGES[hero.get("movementType")]:
    #     for counter in items_list:
    #         g.add((hero_uri, NS.counterBy, GLOBAL_TYPES[counter]))
    # for items_list in ADVANTAGES[hero.get("movementType")]:
    #     for advantage in items_list:
    #         g.add((hero_uri, NS.hasAdvantageOn, GLOBAL_TYPES[advantage]))
    g.add((hero_uri, HERO_PROPERTIES["attackType"], ATTACK_TYPES[hero.get("attackType")]))
    # for items_list in DISADVANTAGES[hero.get("attackType")]:
    #     for counter in items_list:
    #         g.add((hero_uri, NS.counterBy, GLOBAL_TYPES[counter]))
    # for items_list in ADVANTAGES[hero.get("attackType")]:
    #     for advantage in items_list:
    #         g.add((hero_uri, NS.hasAdvantageOn, GLOBAL_TYPES[advantage]))
    g.add((hero_uri, HERO_PROPERTIES["playstyle"], PLAYSTYLES_TYPES[hero.get("playstyle")]))
    # for items_list in DISADVANTAGES[hero.get("playstyle")]:
    #     for counter in items_list:
    #         g.add((hero_uri, NS.counterBy, GLOBAL_TYPES[counter]))
    # for items_list in ADVANTAGES[hero.get("playstyle")]:
    #     for advantage in items_list:
    #         g.add((hero_uri, NS.hasAdvantageOn, GLOBAL_TYPES[advantage]))
    g.add((hero_uri, HERO_PROPERTIES["difficulty"], Literal(int(hero.get("difficulty")), datatype=XSD.integer)))


    for ability in hero.get("abilities"):
        ability_uri = create_uri("Ability" + ability.get("abilityKey"), hero_name)
        # print(f"{ability_uri}\n")
        g.add((ability_uri, RDF.type, OWL.NamedIndividual))
        g.add((ability_uri, RDF.type, NS.Ability))
        g.add((hero_uri, NS.hasAbility, ability_uri))
        g.add((ability_uri, RDFS.label, Literal(ability.get("name"), lang="en")))
        g.add((ability_uri, ABILITY_PROPERTIES["isUltimate"],
               Literal(bool(ability.get("isUltimate")), datatype=XSD.boolean)))
        g.add((ability_uri, ABILITY_PROPERTIES["charges"], Literal(int(ability.get("charges")), datatype=XSD.integer)))
        g.add((ability_uri, ABILITY_PROPERTIES["cooldown"],
               Literal(float(ability.get("cooldown")), datatype=XSD.float)))
        g.add((ability_uri, ABILITY_PROPERTIES["castTime"], Literal(float(ability.get("castTime")), datatype=XSD.float)))
        g.add((ability_uri, ABILITY_PROPERTIES["duration"], Literal(float(ability.get("duration")), datatype=XSD.float)))
        g.add((ability_uri, ABILITY_PROPERTIES["ccDuration"], Literal(float(ability.get("ccDuration")), datatype=XSD.float)))

        g.add((ability_uri, ABILITY_PROPERTIES["distance"], Literal(int(ability.get("distance")), datatype=XSD.integer)))
        g.add((ability_uri, ABILITY_PROPERTIES["radius"], Literal(int(ability.get("radius")), datatype=XSD.integer)))
        g.add((ability_uri, ABILITY_PROPERTIES["damage"], Literal(int(ability.get("damage")), datatype=XSD.integer)))
        g.add((ability_uri, ABILITY_PROPERTIES["heal"], Literal(int(ability.get("heal")), datatype=XSD.integer)))
        g.add((ability_uri, ABILITY_PROPERTIES["shieldHealth"], Literal(int(ability.get("shieldHealth")), datatype=XSD.int)))
        g.add((ability_uri, ABILITY_PROPERTIES["targetType"], TARGET_TYPES[ability.get("targetType")]))
        for tag in ability.get("abilityMechanics"):
            g.add((ability_uri, NS.hasAbilityMechanics, ABILITY_MECHANICS[tag]))

    for teamup in hero.get("teamups"):
        other_hero_name = teamup.get("withHero")
        other_hero_uri = create_uri("Char", other_hero_name)
        # print(f"{other_hero_uri}\n")
        teamup_uri = create_uri("TeamUp", str(hero_name)+"_"+str(other_hero_name))
        # print(f"{teamup_uri}\n")
        g.add((teamup_uri, RDF.type, OWL.NamedIndividual))
        g.add((teamup_uri, RDF.type, NS.TeamUp))
        g.add((hero_uri, NS.partOfTeamUp, teamup_uri))
        g.add((other_hero_uri, NS.partOfTeamUp, teamup_uri))
        g.add((hero_uri, NS.isTeamUpAnchorTo, teamup_uri))
        g.add((teamup_uri, NS.hasHero, hero_uri))
        g.add((teamup_uri, NS.hasHero, other_hero_uri))

g.serialize(destination="Ontology_MarvelRivalsFilledWithHeroes.rdf", format="xml")
print(f"Готово! Всего триплетов в графе: {len(g)}")