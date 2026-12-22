;; spike 0.23: the default seed of a database of its own, run on the backend's nREPL.
;; An owner with a team, an agent user in that team with an access token.
;; A second run changes nothing but the token, whose plain text cannot be read back.
(ns spike023.seed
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

(def onboarded
  {:viewed-tutorial? true :viewed-walkthrough? true
   :onboarding-viewed true :onboarding-questions-answered true})

(defn ensure-profile! [{:keys [::db/conn] :as cfg} email fullname password]
  (or (cmd.profile/get-profile-by-email conn email)
      (let [p (->> (cmd.auth/create-profile cfg {:id (uuid/next) :email email :fullname fullname
                                                 :password (auth/derive-password password)
                                                 :is-active true :props {}})
                   (cmd.auth/create-profile-rels cfg))]
        (db/update! conn :profile {:props (db/tjson (merge (:props p) onboarded))} {:id (:id p)})
        p)))

(defn ensure-team! [{:keys [::db/conn] :as cfg} name owner-id member-id]
  (let [team (or (db/exec-one! conn ["select t.* from team t join team_profile_rel r on r.team_id = t.id
                                      where t.name = ? and r.profile_id = ? and r.is_owner and t.deleted_at is null"
                                     name owner-id])
                 (teams/create-team cfg {:id (uuid/next) :profile-id owner-id :name name
                                         :features (cfeat/get-enabled-features cf/flags)}))]
    (when-not (db/exec-one! conn ["select 1 from team_profile_rel where team_id = ? and profile_id = ?"
                                  (:id team) member-id])
      (teams/add-profile-to-team! cfg (merge (select-keys (perms/assign-role-flags {} :editor)
                                                          [:is-owner :is-admin :can-edit])
                                             {:team-id (:id team) :profile-id member-id})))
    team))

(defn seed! [ws]
  (db/tx-run! sys/system
    (fn [{:keys [::db/conn] :as cfg}]
      (let [owner (ensure-profile! cfg (str "owner@" ws ".devenv") "Owner" "123123")
            agent (ensure-profile! cfg (str "agent@" ws ".devenv") "Agent" "123123")
            team  (ensure-team! cfg ws (:id owner) (:id agent))]
        (db/exec! conn ["delete from access_token where profile_id = ? and name = 'devenv'" (:id agent)])
        {:owner (:email owner) :agent (:email agent) :team (:id team)
         :token (:token (cmd.token/create-access-token cfg (:id agent) "devenv" nil nil))}))))
