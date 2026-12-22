;; pdv's db verify (item 4C.5, D9): every file of the database the backend runs on,
;; opened read-only with this branch's code in a transaction that rolls back, then
;; checked against the file schema. Nothing is written, so a second run tests the
;; same stored state (spike 0.23). Prints one line per file:
;;   pdv-verify<TAB>id<TAB>passed|failed<TAB>project<TAB>name<TAB>what failed
(ns pdv.verify
  (:require
   [app.binfile.common :as bfc]
   [app.common.files.validate :as fval]
   [app.db :as db]
   [app.system :as sys]
   [clojure.string :as str]))

(defn- clean [v]
  (str/replace (str v) #"[\t\n\r]+" " "))

(defn- problem [e]
  (let [data    (ex-data e)
        explain (:app.common.schema/explain data)
        paths   (some->> (:errors explain) (map (fn [{:keys [in value]}] (str in " " (pr-str value)))) (take 5))]
    (if (seq paths)
      (str (or (:code data) "invalid") ": " (str/join "; " paths))
      (str (or (:code data) (.getSimpleName (class e))) ": " (ex-message e)))))

(defn- verify-file [file-id]
  (db/tx-run! (assoc sys/system ::db/read-only true ::db/rollback true)
    (fn [cfg]
      (-> (bfc/get-file cfg file-id :read-only? true :realize? true)
          (fval/validate-file-schema!))
      nil)))

(defn verify []
  (let [files (db/exec! sys/system ["select f.id, f.name, p.name as project
                                       from file f join project p on p.id = f.project_id
                                      where f.deleted_at is null
                                      order by p.name, f.name, f.id"])
        failed (atom 0)]
    (doseq [{:keys [id name project]} files]
      (let [error (try (verify-file id) nil (catch Exception e (problem e)))]
        (when error (swap! failed inc))
        (println (str/join "\t" ["pdv-verify" id (if error "failed" "passed")
                                 (clean project) (clean name) (clean (or error ""))]))))
    {:files (count files) :failed @failed}))
