;; spike 0.23: db verify. Every file of the database opened read-only with this
;; branch's code, in a transaction that rolls back, then checked against the schema.
(ns spike023.verify
  (:require
   [app.binfile.common :as bfc]
   [app.common.files.validate :as fval]
   [app.db :as db]
   [app.system :as sys]))

(defn- verify-file [file-id]
  (db/tx-run! (assoc sys/system ::db/read-only true ::db/rollback true)
    (fn [cfg]
      (-> (bfc/get-file cfg file-id :read-only? true :realize? true)
          (fval/validate-file-schema!))
      nil)))

(defn verify []
  (let [files (db/exec! sys/system ["select id, name from file where deleted_at is null order by name"])]
    (mapv (fn [{:keys [id name]}]
            (try (verify-file id) [name :passed]
                 (catch Exception e
                   [name :failed (or (-> e ex-data :code) (ex-message e))
                    (some->> e ex-data :explain str (take 300) (apply str))])))
          files)))

;; Break a file on purpose: the root frame's name becomes a number, which the
;; schema refuses. Written with the backend's own update, so it is stored data.
(defn break! [file-id]
  (db/tx-run! sys/system
    (fn [cfg]
      (let [file    (bfc/get-file cfg file-id :realize? true :lock-for-update? true)
            page-id (first (get-in file [:data :pages]))]
        (bfc/update-file! cfg (assoc-in file [:data :pages-index page-id :objects
                                               #uuid "00000000-0000-0000-0000-000000000000" :name] 42))
        :broken))))
