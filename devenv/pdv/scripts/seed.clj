;; pdv's default seed for a database of the workspace's own (4C, D78), evaluated
;; by db-seed on the backend's nREPL. From spike 0.23, after ref/pdv's seed.clj:
;; an owner with a team, so a person can log in, and an agent user in that team
;; with an access token, so an agent can call the API. Penpot's own functions do
;; the work. A second run changes nothing but the token, whose plain text cannot
;; be read back: each workspace's token has its own name, so two workspaces on one
;; database keep theirs.
(ns pdv.seed
  (:require
   [app.auth :as auth]
   [app.common.features :as cfeat]
   [app.common.uuid :as uuid]
   [app.config :as cf]
   [app.db :as db]
   [app.rpc.commands.access-token :as cmd.token]
   [app.rpc.commands.auth :as cmd.auth]
   [app.rpc.commands.profile :as cmd.profile]
   [app.rpc.commands.teams :as teams]
   [app.rpc.permissions :as perms]
   [app.system :as sys]))

(def password "123123")

(def ^:private onboarded
  {:viewed-tutorial? true :viewed-walkthrough? true
   :onboarding-viewed true :onboarding-questions-answered true})

(defn- ensure-profile! [{:keys [::db/conn] :as cfg} email fullname]
  (or (cmd.profile/get-profile-by-email conn email)
      (let [p (->> (cmd.auth/create-profile cfg {:id (uuid/next) :email email :fullname fullname
                                                 :password (auth/derive-password password)
                                                 :is-active true :props {}})
                   (cmd.auth/create-profile-rels cfg))]
        (db/update! conn :profile {:props (db/tjson (merge (:props p) onboarded))} {:id (:id p)})
        p)))

(defn- ensure-team! [{:keys [::db/conn] :as cfg} name owner-id member-id]
  (let [team (or (db/exec-one! conn ["select t.* from team t join team_profile_rel r on r.team_id = t.id
                                      where t.name = ? and r.profile_id = ? and r.is_owner
                                        and t.deleted_at is null"
                                     name owner-id])
                 (teams/create-team cfg {:id (uuid/next) :profile-id owner-id :name name
                                         :features (cfeat/get-enabled-features cf/flags)}))]
    (when-not (db/exec-one! conn ["select 1 from team_profile_rel where team_id = ? and profile_id = ?"
                                  (:id team) member-id])
      (teams/add-profile-to-team! cfg (merge (select-keys (perms/assign-role-flags {} :editor)
                                                          [:is-owner :is-admin :can-edit])
                                             {:team-id (:id team) :profile-id member-id})))
    team))

(defn- record-seeded! [conn]
  (when (db/exec-one! conn ["select 1 from information_schema.tables where table_name = 'devenv_meta'"])
    (db/exec! conn ["insert into devenv_meta (key, value) values ('seeded_at', now()::text)
                     on conflict (key) do update set value = excluded.value"])))

(defn seed!
  "Seed the database the backend runs on. `label` names the users and the team
  (`ws2` gives owner@ws2.devenv), `token-name` the agent's token. Prints one
  `pdv-seed KEY=VALUE` line for each thing db-seed writes to agent.json."
  [label token-name]
  (let [result
        (db/tx-run! sys/system
          (fn [{:keys [::db/conn] :as cfg}]
            (let [owner (ensure-profile! cfg (str "owner@" label ".devenv") "Owner")
                  agent (ensure-profile! cfg (str "agent@" label ".devenv") "Agent")
                  team  (ensure-team! cfg label (:id owner) (:id agent))]
              (db/exec! conn ["delete from access_token where profile_id = ? and name = ?"
                              (:id agent) token-name])
              (record-seeded! conn)
              {:owner (:email owner) :email (:email agent) :team (str (:id team))
               :token (:token (cmd.token/create-access-token cfg (:id agent) token-name nil nil))})))]
    (doseq [[k v] result]
      (println (str "pdv-seed " (name k) "=" v)))
    :seeded))
