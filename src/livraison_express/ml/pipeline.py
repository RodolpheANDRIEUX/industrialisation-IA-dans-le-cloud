"""La pipeline de machine learning du notebook (cellule 25) : prétraitement puis régression logistique.

Une seule pipeline porte le prétraitement et le classifieur : les mêmes transformations sont
appliquées à l'entraînement et à la prédiction, et elles voyagent avec le modèle sauvegardé.
"""

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from livraison_express.domain.order import CATEGORICAL_FEATURES, NUMERIC_FEATURES


def build_pipeline(random_state: int) -> Pipeline:
    """Construit la pipeline non entraînée.

    - Variables numériques : imputation par la médiane, puis standardisation.
    - Variables catégorielles : imputation par la modalité la plus fréquente, puis encodage
      one-hot ; une modalité inconnue en production est ignorée au lieu de faire échouer.
    - Classifieur : régression logistique, classes équilibrées (`class_weight="balanced"`).

    Les imputations ne servent pas tant que le contrat `Order` est respecté (il interdit les
    valeurs manquantes) ; elles sont gardées pour rester fidèle au notebook.

    Args:
        random_state: Graine aléatoire du classifieur.
    """
    numeric = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())])
    categorical = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    preprocessor = ColumnTransformer(
        [("numeric", numeric, NUMERIC_FEATURES), ("categorical", categorical, CATEGORICAL_FEATURES)]
    )
    classifier = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=random_state)
    return Pipeline([("preprocessor", preprocessor), ("classifier", classifier)])
