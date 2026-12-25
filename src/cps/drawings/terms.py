"""
The words by which a lecture shows what it is about (DECISIONS.md D345), for each drawing: in English, French,
Italian and Spanish, without accents, as `reading.words` leaves them (a plural is its singular there).

A word that means something else in another course is not among them, or a philosophy lecture is given a
norm's unit ball: "determinants" are of health too, "derivatives" are sold, "integration" is European,
"successioni" are a chapter of Italian law, "poisson" is a fish, "recall that" is in every proof, and
"references" ends every paper. Those stand here in a phrase that means one thing only
(`tests/test_drawings.py` has the texts that caught them).

One that another subject may say all the same, "~" before it, counts only where the text or its course is of
mathematics, statistics or computing (`reading.about`): "discontinuità", LIFO, a market's "punto di equilibrio".
"""

from __future__ import annotations

TERMS: dict[str, str] = {
    # -- algebra, sets, groups ------------------------------------------------------------------
    "linear-map": "linear map|linear transformation|application lineaire|applicazione lineare|applicazioni lineari|"
    "aplicacion lineal|aplicaciones lineales|endomorphism|endomorphisme|endomorfismo|endomorfismi|rotation matrix|"
    "matrice de rotation|matrice di rotazione|matriz de rotacion|matrice de passage|change of basis|"
    "changement de base|cambiamento di base|cambio de base",
    "eigenvectors": "eigenvector|eigenvalue|eigenspace|valeur propre|vecteur propre|espace propre|autovettore|autovettori|"
    "autovalore|autovalori|autovector|autovalor|autovectores|autovalores|valor propio|valores propios|"
    "vectores propios|spectral theorem|theoreme spectral|teorema spettrale|teorema espectral|diagonalizable|"
    "diagonalisable|diagonalizzabile|matrix diagonalization|characteristic polynomial|polynome caracteristique|"
    "polinomio caratteristico|polinomio caracteristico",
    "determinant": "determinant of a matrix|matrix determinant|determinant d'une matrice|determinante di una matrice|"
    "determinante de una matriz|determinant of a|determinant de a|~det a|~det m|~det ab|~det p|cramer's rule|"
    "regle de cramer|regola di cramer|regla de cramer|cofactor expansion|laplace expansion|n-linear alternating|"
    "forme n-lineaire alternee|vandermonde",
    "basis": "linearly independent|linear independence|lineairement independant|lineairement independante|"
    "independance lineaire|~famille libre|~famille generatrice|linearmente indipendenti|indipendenza lineare|"
    "linealmente independientes|independencia lineal|canonical basis|~standard basis|base canonique|base canonica|"
    "spanning set|basis vector|vector space|espace vectoriel|spazio vettoriale|spazi vettoriali|"
    "espacio vectorial|espacios vectoriales",
    "subspace": "vector subspace|linear subspace|subspace|sous-espace vectoriel|sous-espace|sottospazio vettoriale|"
    "sottospazio|sottospazi|subespacio vectorial|subespacio",
    "projection": "orthogonal projection|~projection orthogonale|~proiezione ortogonale|~proiezioni ortogonali|"
    "proyeccion ortogonal|gram-schmidt|inner product|scalar product|dot product|produit scalaire|"
    "prodotto scalare|prodotti scalari|producto escalar|producto interno|orthogonal complement|"
    "supplementaire orthogonal|complemento ortogonale|euclidean space|espace euclidien|spazio euclideo|"
    "orthonormal basis|base orthonormee|base orthonormale|base ortonormale|base ortonormal|hilbert space|"
    "espace de hilbert|spazio di hilbert",
    "quadratic-form": "quadratic form|forme quadratique|forma quadratica|forme quadratiche|forma cuadratica|"
    "bilinear form|forme bilineaire|forma bilineare|forme bilineari|forma bilineal|~sylvester|positive definite|"
    "definie positive|definita positiva|definida positiva|positive semidefinite",
    "matrices": "symmetric matrix|symmetric matrices|matrice symetrique|matrice simmetrica|matrici simmetriche|"
    "matriz simetrica|upper triangular|triangulaire superieure|triangolare superiore|triangular superior|"
    "trigonalisation|trigonalisable|jordan form|reduite de jordan|forma di jordan|antisymmetric matrix|"
    "matrice antisymetrique|matrice antisimmetrica|matrix product|matrix multiplication|produit matriciel|"
    "produit de matrices|prodotto di matrici|producto de matrices|invertible matrix|matrice inversible|"
    "matrice invertibile|~transpose",
    "linear-system": "linear system|system of linear equations|systeme lineaire|systeme d'equations lineaires|sistema lineare|"
    "sistemi lineari|sistema de ecuaciones lineales|sistemas lineales|gaussian elimination|pivot de gauss|"
    "eliminazione di gauss|eliminacion gaussiana|rouche-capelli|row echelon|~echelonnee|metodo di gauss",
    "kernel-image": "rank-nullity|rank theorem|theoreme du rang|teorema del rango|teorema della dimensione|null space|"
    "nullspace|noyau et image|noyau et l'image|kernel and image|kernel of f|noyau de f|ker f|ker u|ker phi|"
    "~im f|nucleo e immagine|nucleo e imagen|nucleo di f|rank of a matrix|rang d'une matrice|rango di una matrice",
    "injective": "injective|surjective|bijective|bijection|surjection|~iniettiva|suriettiva|biiettiva|iniettivita|suriettivita|"
    "~biettiva|inyectiva|sobreyectiva|suprayectiva|biyectiva",
    "divisors": "~order relation|~partial order|partially ordered|~relation d'ordre|~ordre partiel|~relazione d'ordine|"
    "~ordine parziale|~relacion de orden|~orden parcial|hasse diagram|diagramme de hasse|poset|"
    "least common multiple|greatest common divisor|~ppcm|~pgcd|~gcd|minimo comune multiplo|massimo comun divisore|"
    "minimo comun multiplo|maximo comun divisor|divisibility|divisibilite|divisibilita|divisibilidad",
    "modular": "modular arithmetic|arithmetique modulaire|aritmetica modulare|aritmetica modular|congruence modulo|"
    "congruences|congruenze|modulo n|modulo p|mod n|mod p|cyclic group|groupe cyclique|gruppo ciclico|gruppi ciclici|"
    "grupo ciclico|z nz|chinese remainder|restes chinois|resto cinese",
    "sets": "set theory|theorie des ensembles|teoria degli insiemi|teoria de conjuntos|venn diagram|diagramme de venn|"
    "~union and intersection|union et intersection|reunion et intersection|unione e intersezione|"
    "union e interseccion|symmetric difference|difference symetrique|differenza simmetrica|~de morgan|"
    "sample space|spazio campionario|espacio muestral|inclusion-exclusion|operations on sets|"
    "operations sur les ensembles",
    "complex-numbers": "complex number|nombre complexe|numero complesso|numeri complessi|numero complejo|numeros complejos|"
    "complex plane|plan complexe|piano complesso|plano complejo|argand|complex conjugate|conjugue d'un complexe|"
    "roots of unity|racines de l'unite|radici dell'unita",
    "symmetries": "~dihedral|~diedral|gruppo diedrale|~symmetry group|groupe de symetrie|gruppo di simmetria|grupo de simetria|"
    "group of isometries|groupe des isometries|group theory|theorie des groupes|teoria dei gruppi|"
    "teoria de grupos|finite group|groupe fini|gruppo finito|gruppi finiti|grupo finito|abelian group|"
    "groupe abelien|gruppo abeliano|grupo abeliano|normal subgroup|sous-groupe distingue|sottogruppo normale|"
    "group homomorphism|morphisme de groupes|omomorfismo di gruppi",
    "permutations": "permutation|permutazione|permutazioni|permutacion|permutaciones|symmetric group|groupe symetrique|"
    "gruppo simmetrico|grupo simetrico|cycle decomposition|decomposition en cycles",
    # -- analysis -------------------------------------------------------------------------------
    "derivative": "~derivative of|~the derivative|first derivative|second derivative|~derivee|~derivata|~derivate|~derivada|"
    "differentiable|derivable|derivabile|derivabili|differenziabile|diferenciable|tangent line|"
    "product and quotient rules|~quotient rule|~chain rule",
    "continuity": "continuous function|continuous at|uniformly continuous|uniform continuity|fonction continue|"
    "continuite uniforme|continue en a|uniformement continue|funzione continua|funzioni continue|"
    "uniformemente continua|funcion continua|funciones continuas|lipschitz|point of discontinuity|"
    "~discontinuite|~discontinuita|intermediate value theorem|valeurs intermediaires|valori intermedi|"
    "valores intermedios",
    "sequences": "convergent sequence|sequence converges|cauchy sequence|limit of a sequence|suite convergente|"
    "suite numerique|suite de cauchy|suite reelle|suite recurrente|suites adjacentes|limite d'une suite|"
    "successione convergente|successioni numeriche|successione di cauchy|limite di una successione|"
    "limiti di successioni|sucesion convergente|sucesion de cauchy|limite de una sucesion|"
    "sucesiones convergentes|convergence of sequences|bolzano-weierstrass|~subsequence|~suite extraite|"
    "sottosuccessione|monotone convergence theorem",
    "integral": "riemann sum|riemann integral|somme de riemann|integrale de riemann|somma di riemann|integrale di riemann|"
    "suma de riemann|integral de riemann|definite integral|indefinite integral|improper integral|"
    "integrale impropre|integrale generalisee|integrale definito|integrali definiti|integrale improprio|"
    "integral definida|integral impropia|integration by parts|integration par parties|integrazione per parti|"
    "integracion por partes|~change of variable|~changement de variable|antiderivative|primitive de f|"
    "trapezoidal rule|methode des trapezes|metodo dei trapezi|fundamental theorem of calculus|"
    "theoreme fondamental de l'analyse|teorema fondamentale del calcolo|lebesgue integral|integrable",
    "taylor": "taylor series|taylor expansion|taylor polynomial|taylor's theorem|taylor-young|taylor-lagrange|"
    "formule de taylor|formula di taylor|formula de taylor|maclaurin|developpement limite|sviluppo di taylor|"
    "sviluppi di taylor|polinomio di taylor|polinomio de taylor|desarrollo de taylor|desarrollo limitado",
    "extrema": "~extremum|~extrema|~local maximum|~local minimum|~maximum local|~minimum local|~massimo locale|~minimo locale|"
    "massimi e minimi|~maximo local|~minimo local|~critical point|stationary point|~point critique|~punto critico|"
    "~punti critici|punto stazionario|punti stazionari|~puntos criticos|~inflection point|~point d'inflexion|"
    "~punto di flesso|~punto de inflexion",
    "convexity": "convex function|~convexity of|fonction convexe|funzione convessa|funzioni convesse|funcion convexa|"
    "funciones convexas|jensen's inequality|inegalite de jensen|disuguaglianza di jensen|convex optimization|"
    "convex optimisation|optimisation convexe|strictly convex|strictement convexe",
    "gradient": "gradient vector|gradient of f|gradient de f|gradiente di f|gradiente de f|gradient of the loss|nabla|"
    "~level curve|~level set|~contour line|~ligne de niveau|~courbe de niveau|~curva di livello|~curve di livello|"
    "~linee di livello|~insieme di livello|~curva de nivel|~curvas de nivel|partial derivative|derivee partielle|"
    "derivata parziale|derivate parziali|derivada parcial|derivadas parciales|directional derivative|"
    "derivee directionnelle|derivata direzionale|functions of several variables|"
    "fonctions de plusieurs variables|funzioni di piu variabili|funciones de varias variables",
    "critical-points": "saddle point|point selle|point col|punto di sella|punti di sella|punto de silla|puntos de silla|"
    "hessian matrix|hessian|matrice hessienne|hessienne|matrice hessiana|hessiana|matriz hessiana",
    "function-convergence": "uniform convergence|pointwise convergence|convergence uniforme|~convergence simple|~suite de fonctions|"
    "~sequence of functions|convergenza uniforme|convergenza puntuale|~successioni di funzioni|"
    "~successione di funzioni|convergencia uniforme|convergencia puntual|~sucesiones de funciones|"
    "~series of functions|~serie de fonctions|~serie di funzioni|~series de funciones|dominated convergence|"
    "convergence dominee|convergenza dominata",
    "open-closed": "~open set|~closed set|~partie ouverte|~partie fermee|~ensemble ouvert|~ensemble ferme|boule ouverte|boule fermee|"
    "~compactness|compact set|compact space|~compacite|~partie compacte|~insieme aperto|~insiemi aperti|"
    "~insieme chiuso|~insiemi chiusi|~compattezza|insieme compatto|conjunto abierto|conjunto cerrado|~compacidad|"
    "conjunto compacto|metric space|espace metrique|spazio metrico|spazi metrici|espacio metrico|"
    "topological space|espace topologique|spazio topologico|espacio topologico|heine-borel|connected set|"
    "connexite par arcs|connexe par arcs",
    "norms": "unit ball|boule unite|palla unitaria|bola unitaria|normed space|normed vector space|"
    "espace vectoriel norme|espace norme|spazio normato|spazi normati|espacio normado|equivalent norms|"
    "~normes equivalentes|~norme equivalenti|~normas equivalentes|euclidean norm|norme euclidienne|"
    "norma euclidea|manhattan distance|triangle inequality|inegalite triangulaire|disuguaglianza triangolare|"
    "banach space|espace de banach|spazio di banach",
    "phase-portrait": "phase portrait|portrait de phase|ritratto di fase|retrato de fase|~equilibrium point|~point d'equilibre|"
    "~punto di equilibrio|~punti di equilibrio|~punto de equilibrio|differential system|systeme differentiel|"
    "sistema differenziale|sistemi differenziali|sistema de ecuaciones diferenciales|~dynamical system|"
    "~systeme dynamique|~sistema dinamico|~sistemi dinamici|~sistemas dinamicos|lyapunov function|"
    "fonction de lyapunov|liapounov",
    "slope-field": "differential equation|equation differentielle|equazione differenziale|equazioni differenziali|"
    "ecuacion diferencial|ecuaciones diferenciales|slope field|cauchy-lipschitz|cauchy problem|"
    "probleme de cauchy|problema di cauchy|problema de cauchy|picard-lindelof|initial value problem",
    "fourier": "fourier series|fourier coefficient|serie de fourier|coefficient de fourier|serie di fourier|"
    "coefficienti di fourier|coeficientes de fourier|gibbs phenomenon|trigonometric series|parseval",
    "power-series": "power series|serie entiere|serie di potenze|serie de potencias|radius of convergence|rayon de convergence|"
    "raggio di convergenza|radio de convergencia|holomorphic|holomorphe|olomorfa|olomorfe|holomorfa|"
    "analytic function|fonction analytique|cauchy-hadamard",
    "mean-value": "mean value theorem|accroissements finis|theoreme de rolle|rolle's theorem|teorema di rolle|"
    "teorema de rolle|teorema di lagrange|teorema del valore medio|teorema del valor medio",
    "known-graphs": "logarithm function|natural logarithm|fonction logarithme|logarithme neperien|fonctions usuelles|"
    "fonctions de reference|exponential function|fonction exponentielle|funzioni elementari|"
    "funzione esponenziale|funzione logaritmo|logaritmo naturale|funciones elementales|funcion exponencial|"
    "funcion logaritmo|elementary functions|trigonometric function|fonction trigonometrique|"
    "funzioni trigonometriche|funciones trigonometricas|arctan|arcsin",
    "lagrange": "lagrange multiplier|multiplicateur de lagrange|moltiplicatore di lagrange|moltiplicatori di lagrange|"
    "multiplicadores de lagrange|constrained optimization|constrained optimisation|"
    "optimisation sous contrainte|extrema lies|ottimizzazione vincolata|optimizacion con restricciones|~kkt|"
    "karush-kuhn-tucker",
    # -- chance ---------------------------------------------------------------------------------
    "distributions": "probability distribution|loi de probabilite|~loi normale|normal distribution|distribuzione normale|"
    "distribucion normal|gaussian distribution|exponential distribution|loi exponentielle|"
    "distribuzione esponenziale|distribucion exponencial|uniform distribution|~loi uniforme|"
    "distribuzione uniforme|distribucion uniforme|binomial distribution|loi binomiale|"
    "distribuzione binomiale|distribucion binomial|geometric distribution|loi geometrique|"
    "poisson distribution|loi de poisson|distribuzione di poisson|distribucion de poisson|random variable|"
    "variable aleatoire|variabile aleatoria|variabili aleatorie|variable aleatoria|variables aleatorias|"
    "probability density|densite de probabilite|densita di probabilita|densidad de probabilidad",
    "normal-areas": "standard deviation|ecart-type|deviazione standard|scarto quadratico medio|desviacion estandar|"
    "desviacion tipica|z-score|normal distribution|~loi normale|distribuzione normale|distribucion normal|"
    "standard normal|loi normale centree reduite|normale standard|~quantile|~quantili|~cuantil|~cuantiles",
    "box-plot": "box plot|boxplot|boite a moustaches|diagramme en boite|~quartile|~quartili|~cuartil|~cuartiles|"
    "interquartile range|~mediane|~median|~mediana|descriptive statistics|statistique descriptive|"
    "statistica descrittiva|estadistica descriptiva",
    "correlation": "correlation coefficient|coefficient de correlation|coefficiente di correlazione|"
    "coeficiente de correlacion|~correlation|~correlazione|~correlacion|~covariance|~covarianza|scatter plot|"
    "nuage de points|diagramma di dispersione|diagrama de dispersion",
    "test-errors": "hypothesis test|hypothesis testing|test d'hypothese|test statistique|test di ipotesi|"
    "verifica di ipotesi|verifica delle ipotesi|contraste de hipotesis|contrastes de hipotesis|type i error|"
    "type ii error|erreur de premiere espece|erreur de type i|errore di primo tipo|error de tipo i|p-value|"
    "valeur p|p-valeur|valore p|p-valor|~significance level|niveau de signification|livello di significativita|"
    "nivel de significacion|neyman-pearson|null hypothesis|hypothese nulle|ipotesi nulla|hipotesis nula|"
    "power of the test|puissance du test|potenza del test|t-test|chi-squared test|test du khi",
    "confidence-intervals": "confidence interval|intervalle de confiance|intervallo di confidenza|intervalli di confidenza|"
    "intervalo de confianza|intervalos de confianza|~confidence level|~niveau de confiance",
    "probability-tree": "conditional probability|conditional probabilities|probabilite conditionnelle|probabilita condizionata|"
    "probabilita condizionate|probabilidad condicionada|~bayes|bayes' theorem|law of total probability|"
    "probabilites totales|probabilita totali|probabilidad total|probability tree|arbre de probabilites|"
    "independent events|evenements independants|eventi indipendenti|sucesos independientes",
    "distribution-function": "cumulative distribution function|distribution function|fonction de repartition|"
    "funzione di ripartizione|funzioni di ripartizione|funcion de distribucion|~cdf",
    "central-limit": "central limit theorem|theoreme central limite|theoreme limite central|teorema del limite centrale|"
    "teorema centrale del limite|teorema central del limite|teorema del limite central|"
    "law of large numbers|loi des grands nombres|legge dei grandi numeri|ley de los grandes numeros|"
    "convergence in distribution|convergence en loi|convergenza in legge|convergencia en distribucion",
    "markov-chain": "markov chain|chaine de markov|catena di markov|catene di markov|cadena de markov|cadenas de markov|"
    "stationary distribution|loi stationnaire|distribuzione stazionaria|distribucion estacionaria|"
    "~transition matrix|matrice de transition|matrice di transizione|matriz de transicion|absorbing state",
    "bias-variance": "bias-variance|bias and variance|biais-variance|biais et variance|sesgo y varianza|"
    "unbiased estimator|estimateur sans biais|stimatore non distorto|stimatori non distorti|"
    "stimatore corretto|estimador insesgado|~estimator|~estimateur|stimatore|stimatori|~estimador|~estimadores|"
    "mean squared error|erreur quadratique moyenne|errore quadratico medio|error cuadratico medio|"
    "maximum likelihood|maximum de vraisemblance|massima verosimiglianza|maxima verosimilitud|cramer-rao",
    "least-squares": "linear regression|regression lineaire|regressione lineare|regresion lineal|least squares|"
    "moindres carres|minimi quadrati|minimos cuadrados|residual sum of squares|sum of squared residuals|"
    "somme des carres des residus|coefficient of determination|coefficient de determination|ols estimator",
    "mean-median": "mean and median|moyenne et mediane|media e mediana|media y mediana|skewness|skewed distribution|"
    "coefficient d'asymetrie|indice di asimmetria|coeficiente de asimetria|measures of central tendency|"
    "tendance centrale|tendenza centrale|tendencia central|log-normal|lognormal",
    "posterior": "posterior distribution|posterior probability|posterior mean|prior distribution|loi a priori|"
    "loi a posteriori|distribuzione a priori|distribuzione a posteriori|distribucion a priori|"
    "distribucion a posteriori|bayesian inference|bayesian statistics|bayesian|inference bayesienne|"
    "statistique bayesienne|bayesien|inferenza bayesiana|statistica bayesiana|bayesiano|"
    "inferencia bayesiana|estadistica bayesiana|conjugate prior|loi conjuguee|maximum a posteriori",
    # -- computing ------------------------------------------------------------------------------
    "search-tree": "binary search tree|~bst|arbre binaire de recherche|albero binario di ricerca|alberi binari di ricerca|"
    "arbol binario de busqueda|arboles binarios de busqueda|avl tree|arbre avl|red-black tree|"
    "arbre rouge-noir",
    "tree-walk": "tree traversal|parcours d'arbre|parcours d'un arbre|parcours prefixe|parcours infixe|parcours suffixe|"
    "parcours postfixe|preorder|pre-order|inorder|in-order traversal|postorder|post-order|visita in ordine|"
    "visita anticipata|visita simmetrica|visita posticipata|preorden|inorden|postorden|binary tree|"
    "arbre binaire|albero binario|alberi binari|arbol binario|arboles binarios",
    "heap": "binary heap|max-heap|min-heap|heapsort|heapify|heap property|~priority queue|~file de priorite|"
    "~coda di priorita|cola de prioridad|tas binaire|tas max|tas min|tri par tas|structure de tas",
    "graph-distance": "breadth-first|~bfs|parcours en largeur|visita in ampiezza|recorrido en anchura|busqueda en anchura|"
    "depth-first|~dfs|parcours en profondeur|visita in profondita|busqueda en profundidad|graph theory|"
    "theorie des graphes|teoria dei grafi|teoria de grafos|adjacency matrix|adjacency list|"
    "matrice d'adjacence|liste d'adjacence|matrice di adiacenza|lista di adiacenza|matriz de adyacencia|"
    "graph traversal|parcours de graphe",
    "shortest-path": "shortest path|plus court chemin|plus courts chemins|cammino minimo|cammini minimi|camino mas corto|"
    "camino minimo|caminos minimos|dijkstra|bellman-ford|floyd-warshall|~weighted graph|graphe pondere|"
    "grafo pesato|grafo ponderado",
    "bridge": "~connected component|~composante connexe|componente connessa|componenti connesse|componente conexa|"
    "componentes conexas|connected graph|graphe connexe|grafo connesso|grafi connessi|grafo conexo|"
    "spanning tree|arbre couvrant|albero ricoprente|arbol de expansion|cut vertex|eulerian path|"
    "eulerian cycle|graphe eulerien|cycle eulerien|grafo euleriano|graph theory|theorie des graphes|"
    "teoria dei grafi|teoria de grafos",
    "growth": "time complexity|algorithmic complexity|computational complexity|complexite algorithmique|"
    "complexite en temps|complexite temporelle|complessita computazionale|complessita temporale|"
    "complejidad computacional|complejidad temporal|~big o|big-o notation|~o notation|~notation o|~notazione o|"
    "asymptotic complexity|asymptotic notation|logarithmic time|quadratic time|o n log n|o n 2|o log n|"
    "worst-case complexity|~pire cas|~caso peggiore|~peor caso",
    "stack-queue": "~lifo|~fifo|call stack|pile d'appels|stacks and queues|piles et files|pile e code|pilas y colas|"
    "stack data structure|push and pop|~empiler|depiler|abstract data type|type abstrait de donnees",
    "references": "~mutable|~immutable|~aliasing|shallow copy|deep copy|copie superficielle|copie profonde|copia superficiale|"
    "copia profonda|pass by reference|passage par reference|passaggio per riferimento|paso por referencia|"
    "object reference|reference semantics|~pointer|~pointeur|~puntatore|~puntatori|~puntero|~punteros|"
    "python list|listes python|liste python",
    "slices": "~slicing|list slicing|array slicing|list index|array indexing|negative index|index negatif|numpy|"
    "sous-liste|~sottolista|~sublista|listes en python|liste in python|listas en python",
    "automaton": "~automaton|~automata|automate fini|automates finis|automa a stati finiti|automi a stati finiti|"
    "automata finito|automatas finitos|finite state machine|regular language|langage regulier|"
    "langage rationnel|linguaggio regolare|linguaggi regolari|lenguaje regular|lenguajes regulares|~dfa|~nfa|"
    "regular expression|expression reguliere|espressione regolare|espressioni regolari|expresion regular",
    "recursion": "~recursion|recursive function|recursive call|~recursivite|fonction recursive|appel recursif|~ricorsione|"
    "funzione ricorsiva|funzioni ricorsive|~recursividad|funcion recursiva|~fibonacci|memoization|memoisation|"
    "dynamic programming|programmation dynamique|programmazione dinamica|programacion dinamica",
    "hash-table": "hash table|hash function|hash map|~hashing|table de hachage|fonction de hachage|hachage|tabella hash|"
    "tabelle hash|funzione hash|tabla hash|tablas hash|funcion hash",
    "logic": "logic gate|porte logique|porte logiche|porta logica|puerta logica|puertas logicas|boolean algebra|"
    "algebre de boole|algebra di boole|algebra booleana|algebra de boole|truth table|table de verite|"
    "tabella di verita|tabelle di verita|tavola di verita|tabla de verdad|~xor|~nand|propositional logic|"
    "logique propositionnelle|calcul propositionnel|logica proposizionale|logica proposicional",
    "sorting": "sorting algorithm|insertion sort|selection sort|bubble sort|merge sort|quicksort|tri par insertion|"
    "tri par selection|tri a bulles|tri fusion|tri rapide|algorithme de tri|algoritmo di ordinamento|"
    "algoritmi di ordinamento|algoritmo de ordenamiento|algoritmos de ordenamiento|algoritmo de ordenacion|"
    "ordinamento per inserimento",
    "inheritance": "class inheritance|multiple inheritance|heritage multiple|heritage de classe|~subclass|~sous-classe|"
    "~sottoclasse|~sottoclassi|~subclase|~superclass|~superclasse|~classe mere|~classe fille|object-oriented|"
    "orientee objet|oriente objet|orientata agli oggetti|programmazione a oggetti|programmazione ad oggetti|"
    "orientada a objetos|method overriding|redefinition de methode|~abstract class|classe abstraite|"
    "classe astratta|clase abstracta|~virtual function|methode virtuelle",
    # -- learning -------------------------------------------------------------------------------
    "network": "neural network|reseau de neurones|reseaux de neurones|rete neurale|reti neurali|red neuronal|"
    "redes neuronales|multilayer perceptron|~mlp|perceptron multicouche|percettrone multistrato|hidden layer|"
    "couche cachee|strato nascosto|strati nascosti|capa oculta|capas ocultas|~feedforward|"
    "fully connected layer|deep learning|apprentissage profond",
    "activations": "activation function|fonction d'activation|funzione di attivazione|funzioni di attivazione|"
    "funcion de activacion|funciones de activacion|relu|~sigmoid|~sigmoide|tanh|leaky relu|vanishing gradient",
    "learning-rate": "gradient descent|descente de gradient|descente du gradient|discesa del gradiente|discesa di gradiente|"
    "descenso de gradiente|descenso del gradiente|descenso por gradiente|learning rate|taux d'apprentissage|"
    "tasso di apprendimento|tasa de aprendizaje|~sgd|stochastic gradient|gradient stochastique|"
    "gradiente stocastico|gradiente estocastico|adam optimizer",
    "overfitting": "overfitting|overfit|surapprentissage|sur-apprentissage|sovradattamento|sobreajuste|underfitting|"
    "sous-apprentissage|generalization error|erreur de generalisation|errore di generalizzazione|"
    "cross-validation|validation croisee|validazione incrociata|validacion cruzada|~early stopping|"
    "validation set|validation loss|training loss|ensemble de validation",
    "backpropagation": "backpropagation|back-propagation|backprop|retropropagation|retropropagazione|retropropagacion|"
    "computational graph|computation graph|graphe de calcul|grafo computazionale|grafo computacional|"
    "automatic differentiation|differentiation automatique|autograd|backward pass",
    "convolution": "~convolution|convolutional|convolutionnel|convolutionnelle|reseau convolutif|convoluzione|convoluzionale|"
    "convolucion|convolucional|~cnn|convnet|~receptive field|~champ receptif|~feature map",
    "pooling": "max pooling|max-pooling|average pooling|pooling layer|couche de pooling",
    "separable": "linearly separable|linear separability|lineairement separable|linearmente separabile|"
    "linearmente separabili|linealmente separable|perceptron|percettrone|linear classifier|"
    "classifieur lineaire|classificatore lineare|clasificador lineal|decision boundary|"
    "frontiere de decision|frontiera di decisione|frontera de decision|xor problem|logistic regression|"
    "regression logistique|regressione logistica|regresion logistica",
    "support-vectors": "support vector|support vector machine|~svm|vecteur de support|vecteur support|vettore di supporto|"
    "vettori di supporto|vector de soporte|vectores de soporte|maximum margin|marge maximale|"
    "margine massimo|margen maximo|kernel trick|astuce du noyau",
    "nearest-neighbours": "nearest neighbor|nearest neighbour|k-nn|~knn|plus proche voisin|plus proches voisins|"
    "vicini piu vicini|k vicini|vicino piu prossimo|vecino mas cercano|vecinos mas cercanos",
    "k-means": "k-means|kmeans|k-moyennes|~clustering|cluster analysis|~centroid|~centroide|~centroidi",
    "decision-tree": "~decision tree|~arbre de decision|~albero decisionale|~alberi decisionali|~albero di decisione|"
    "~arbol de decision|~arboles de decision|random forest|foret aleatoire|foresta casuale|gini impurity|"
    "~information gain|~gain d'information",
    "principal-components": "principal component|principal component analysis|~pca|composante principale|"
    "analyse en composantes principales|~acp|componente principale|componenti principali|"
    "componente principal|componentes principales|singular value decomposition|"
    "decomposition en valeurs singulieres|~svd|dimensionality reduction|reduction de dimension",
    "confusion-matrix": "confusion matrix|matrice de confusion|matrice di confusione|matriz de confusion|precision and recall|"
    "precision et rappel|precision e recall|precision y recall|~false positive|~faux positif|~falso positivo|"
    "~falsi positivi|~falsos positivos|~false negative|~faux negatif|~falsi negativi|~falsos negativos|f1 score|"
    "f1-score|sensitivity and specificity|sensibilite et specificite|sensibilita e specificita",
    "roc-curve": "roc curve|courbe roc|curva roc|curve roc|roc auc|~auc|~area under the curve|~aire sous la courbe",
    "attention-mask": "~attention mechanism|self-attention|~mecanisme d'attention|~auto-attention|~meccanismo di attenzione|"
    "~mecanismo de atencion|transformer model|transformer architecture|architecture transformer|causal mask|"
    "masked attention|multi-head|large language model|~language model|~modele de langue|modele de langage|"
    "~modello linguistico|~modelli linguistici|~modelo de lenguaje|~gpt|~bert",
    "architectures": "residual connection|residual block|resnet|skip connection|connexion residuelle|recurrent neural|"
    "recurrent network|reseau recurrent|rete ricorrente|reti ricorrenti|red recurrente|~rnn|lstm|"
    "autoencoder|auto-encodeur|autoencodeur|variational autoencoder|~vae|latent space|espace latent|"
    "dropout layer|dropout rate|dropout regularization",
    "embeddings": "word embedding|~embedding|word2vec|glove vectors|plongement lexical|plongement de mots|word vector|"
    "vecteur de mots|cosine similarity|similarite cosinus|similarita del coseno",
    "penalties": "~lasso|ridge regression|regression ridge|~elastic net|l1 regularization|l2 regularization|"
    "regularisation l1|regularisation l2|regolarizzazione l1|regolarizzazione l2|regularizacion l1|"
    "weight decay|l1 penalty|l2 penalty|penalisation l1|penalisation l2",
    "grid-world": "reinforcement learning|apprentissage par renforcement|apprendimento per rinforzo|"
    "aprendizaje por refuerzo|q-learning|markov decision process|processus de decision markovien|"
    "value iteration|policy iteration|bellman equation|equation de bellman|equazione di bellman|"
    "greedy policy|policy gradient|~value function|gridworld",
    "fairness": "algorithmic fairness|group fairness|fairness metric|fairness criteria|fair machine learning|"
    "fairness in machine learning|equite algorithmique|equita algoritmica|equidad algoritmica|"
    "demographic parity|parite demographique|parita demografica|paridad demografica|equalized odds|"
    "equalised odds|algorithmic bias|biais algorithmique|biais des algorithmes|bias algoritmico|"
    "sesgo algoritmico|sesgos algoritmicos|algorithmic discrimination|discrimination algorithmique|"
    "protected attribute|attribut sensible",
}
