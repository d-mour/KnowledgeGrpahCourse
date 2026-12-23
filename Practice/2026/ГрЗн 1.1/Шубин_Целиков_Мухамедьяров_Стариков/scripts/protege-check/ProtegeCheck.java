import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;
import java.util.stream.*;

import org.semanticweb.HermiT.ReasonerFactory;
import org.semanticweb.owlapi.apibinding.OWLManager;
import org.semanticweb.owlapi.model.*;
import org.semanticweb.owlapi.reasoner.*;


/**
 * Проверка онтологии библиотеками Protégé 5.6.9 без графического интерфейса:
 *  1) OWL API + HermiT — согласованность, классификация, выведенные факты;
 */
public class ProtegeCheck {
    static final String CIV = "https://civ6-kg.example/ontology#";
    static final String RES = "https://civ6-kg.example/resource/";

    public static void main(String[] args) throws Exception {
        File root = new File(args[0]);
        File owl = new File(root, "ontology/civ6.owl");

        // ---------- HermiT
        OWLOntologyManager m = OWLManager.createOWLOntologyManager();
        OWLOntology ont = m.loadOntologyFromOntologyDocument(owl);
        OWLDataFactory df = m.getOWLDataFactory();
        System.out.println("Аксиом: " + ont.getAxiomCount() + ", логических: " + ont.getLogicalAxiomCount());

        org.semanticweb.owlapi.profiles.OWLProfileReport profile =
                new org.semanticweb.owlapi.profiles.OWL2DLProfile().checkOntology(ont);
        System.out.println("Профиль OWL 2 DL: " + (profile.isInProfile() ? "да" : "НЕТ"));
        profile.getViolations().stream().limit(10).forEach(v -> System.out.println("  нарушение: " + v));
        require(profile.isInProfile(), "Онтология должна оставаться в OWL 2 DL");

        // Требования практического задания 3_1 семинара: >= 8 классов, 6 объектных и 10 свойств-данных
        int classes = ont.getClassesInSignature().size(), objProps = ont.getObjectPropertiesInSignature().size(),
            dataProps = ont.getDataPropertiesInSignature().size(), individuals = ont.getIndividualsInSignature().size();
        System.out.println("Классов: " + classes + ", объектных свойств: " + objProps + ", свойств-данных: " + dataProps
                + ", экземпляров: " + individuals + " | задание 3_1 (>=8, >=6, >=10): "
                + (classes >= 8 && objProps >= 6 && dataProps >= 10 ? "выполнено" : "НЕ ВЫПОЛНЕНО"));
        require(classes == 34 && objProps == 21 && dataProps == 12 && individuals == 673,
                "Ожидались 34 класса, 21 объектное свойство, 12 свойств-данных и 673 экземпляра");

        long t = System.currentTimeMillis();
        OWLReasoner r = new ReasonerFactory().createReasoner(ont);
        boolean consistent = r.isConsistent();
        System.out.println("HermiT: онтология согласована = " + consistent);
        require(consistent, "Онтология несогласована");
        r.precomputeInferences(InferenceType.CLASS_HIERARCHY, InferenceType.CLASS_ASSERTIONS,
                InferenceType.OBJECT_PROPERTY_ASSERTIONS);
        System.out.println("Классификация: " + (System.currentTimeMillis() - t) + " мс");

        Set<OWLClass> unsat = r.getUnsatisfiableClasses().getEntitiesMinusBottom();
        System.out.println("Невыполнимые классы: " + (unsat.isEmpty() ? "нет" : unsat));
        require(unsat.isEmpty(), "Есть невыполнимые классы");

        // Каждый именованный экземпляр должен попасть ровно в одну основную ветвь.
        List<String> branches = List.of("GameObjectSpecification", "ProcessSpecification",
                "ReferenceCategory", "RelationSpecification");
        Map<String, Set<OWLNamedIndividual>> groups = new LinkedHashMap<>();
        for (String branch : branches) {
            Set<OWLNamedIndividual> group = r.getInstances(df.getOWLClass(IRI.create(CIV + branch)), false)
                    .getFlattened();
            groups.put(branch, group);
            System.out.println("Основная ветвь " + branch + ": " + group.size());
        }
        for (OWLNamedIndividual individual : ont.getIndividualsInSignature()) {
            long membership = groups.values().stream().filter(group -> group.contains(individual)).count();
            require(membership == 1, "Нет однозначной основной категории: " + individual);
        }
        for (String[] example : List.of(
                new String[]{"BUILDING_MADRASA", "MaterialObjectSpecification"},
                new String[]{"UNIT_ARABIAN_MAMLUK", "AgentSpecification"},
                new String[]{"LEADER_SALADIN", "AgentSpecification"},
                new String[]{"CIVILIZATION_ARABIA", "SocialObjectSpecification"},
                new String[]{"TECH_ROCKETRY", "InformationObjectSpecification"},
                new String[]{"GOVERNMENT_CLASSICAL_REPUBLIC", "GovernanceSpecification"},
                new String[]{"POLICY_MILITARY_RESEARCH", "GovernanceSpecification"},
                new String[]{"PROJECT_LAUNCH_MARS_REACTOR", "ProcessSpecification"},
                new String[]{"ERA_ATOMIC", "ReferenceCategory"},
                new String[]{"BONUS_0001", "RelationSpecification"})) {
            require(r.getInstances(df.getOWLClass(IRI.create(CIV + example[1])), false).containsEntity(
                    df.getOWLNamedIndividual(IRI.create(RES + example[0]))),
                    "Неверная категория: " + Arrays.toString(example));
        }

        for (String c : List.of("UniqueDistrict", "UniqueBuilding", "UniqueUnit")) {
            Set<OWLNamedIndividual> inds = r.getInstances(df.getOWLClass(IRI.create(CIV + c)), false).getFlattened();
            System.out.println("Выведено " + c + ": " + inds.size() + " " + names(inds));
            int expected = c.equals("UniqueDistrict") ? 7 : c.equals("UniqueBuilding") ? 4 : 21;
            require(inds.size() == expected, "Изменилась классификация " + c);
        }

        OWLObjectProperty dependsOn = df.getOWLObjectProperty(IRI.create(CIV + "dependsOn"));
        OWLNamedIndividual reactor = df.getOWLNamedIndividual(IRI.create(RES + "PROJECT_LAUNCH_MARS_REACTOR"));
        Set<OWLNamedIndividual> deps = r.getObjectPropertyValues(reactor, dependsOn).getFlattened();
        System.out.println("Выведено dependsOn для «Реакторного марсианского модуля»: " + deps.size());
        require(deps.size() == 56, "Изменились зависимости марсианского модуля");

        OWLObjectProperty unlocks = df.getOWLObjectProperty(IRI.create(CIV + "unlocks"));
        OWLNamedIndividual rocketry = df.getOWLNamedIndividual(IRI.create(RES + "TECH_ROCKETRY"));
        System.out.println("Выведено unlocks для «Ракетостроения»: "
                + names(r.getObjectPropertyValues(rocketry, unlocks).getFlattened()));

        // Запросы DL Query из сценария показа (конспект, часть 9)
        OWLObjectProperty isUniqueTo = df.getOWLObjectProperty(IRI.create(CIV + "isUniqueTo"));
        OWLObjectProperty providesBonus = df.getOWLObjectProperty(IRI.create(CIV + "providesBonus"));
        OWLObjectProperty bonusYield = df.getOWLObjectProperty(IRI.create(CIV + "bonusYield"));
        Map<String, OWLClassExpression> dl = new LinkedHashMap<>();
        dl.put("UniqueBuilding", df.getOWLClass(IRI.create(CIV + "UniqueBuilding")));
        dl.put("isUniqueTo value CIVILIZATION_ARABIA",
                df.getOWLObjectHasValue(isUniqueTo, df.getOWLNamedIndividual(IRI.create(RES + "CIVILIZATION_ARABIA"))));
        dl.put("dependsOn value TECH_ROCKETRY", df.getOWLObjectHasValue(dependsOn, rocketry));
        dl.put("Building and providesBonus some (bonusYield value YIELD_SCIENCE)",
                df.getOWLObjectIntersectionOf(df.getOWLClass(IRI.create(CIV + "Building")),
                        df.getOWLObjectSomeValuesFrom(providesBonus, df.getOWLObjectHasValue(bonusYield,
                                df.getOWLNamedIndividual(IRI.create(RES + "YIELD_SCIENCE"))))));
        int[] expectedAnswers = {4, 2, 12, 7};
        int queryIndex = 0;
        for (Map.Entry<String, OWLClassExpression> e : dl.entrySet()) {
            Set<OWLNamedIndividual> res = r.getInstances(e.getValue(), false).getFlattened();
            System.out.println("DL Query «" + e.getKey() + "»: " + res.size() + " " + names(res));
            require(res.size() == expectedAnswers[queryIndex++], "Изменился ответ DL Query: " + e.getKey());
        }
        r.dispose();

        // Ошибочное смешение основных категорий должно обнаруживаться логически.
        for (String[] invalid : List.of(
                new String[]{"ERA_ATOMIC", "MaterialObjectSpecification"},
                new String[]{"PROJECT_LAUNCH_MARS_REACTOR", "MaterialObjectSpecification"},
                new String[]{"CIVILIZATION_ARABIA", "MaterialObjectSpecification"},
                new String[]{"BONUS_0001", "GameObjectSpecification"},
                new String[]{"TECH_ROCKETRY", "GovernanceSpecification"})) {
            OWLAxiom badType = df.getOWLClassAssertionAxiom(df.getOWLClass(IRI.create(CIV + invalid[1])),
                    df.getOWLNamedIndividual(IRI.create(RES + invalid[0])));
            m.addAxiom(ont, badType);
            OWLReasoner broken = new ReasonerFactory().createReasoner(ont);
            try {
                require(!broken.isConsistent(), "Не поймано смешение категорий: " + Arrays.toString(invalid));
                System.out.println("Поймано смешение категорий: " + Arrays.toString(invalid));
            } finally {
                broken.dispose();
                m.removeAxiom(ont, badType);
            }
        }
        System.out.println("Проверки иерархии и регрессии: пройдены");

    }

    static void require(boolean condition, String message) {
        if (!condition) throw new IllegalStateException(message);
    }

    static String names(Set<OWLNamedIndividual> inds) {
        return inds.stream().map(i -> i.getIRI().toString().replace(RES, "")).sorted()
                .collect(Collectors.joining(", ", "[", "]"));
    }
}
