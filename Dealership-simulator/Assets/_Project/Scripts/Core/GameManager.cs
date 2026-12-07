using UnityEngine;
namespace PineRidge.Core
{
    public class GameManager : MonoBehaviour
    {
        public static GameManager Instance { get; private set; }

        [SerializeField] private int startingCash = 50000;
        [SerializeField] private int startingReputation = 50;

        public int CurrentCash { get; private set; }
        public int Reputation { get; private set; }

        private void Awake()
        {
            if (Instance != null) { Destroy(gameObject); return; }
            Instance = this;
            DontDestroyOnLoad(gameObject);
            CurrentCash = startingCash;
            Reputation = startingReputation;
        }

        public void AddCash(int amount)
        {
            CurrentCash += amount;
            GameEvents.PublishCash(CurrentCash);
            GameEvents.PublishNotify(string.Format("Cash: {0:+$0;-$0;$0}", amount));
        }

        public bool SpendCash(int amount)
        {
            if (CurrentCash >= amount) { AddCash(-amount); return true; }
            GameEvents.PublishNotify("Not enough cash!");
            return false;
        }

        public void ChangeReputation(int delta)
        {
            Reputation = Mathf.Clamp(Reputation + delta, 0, 100);
            GameEvents.PublishReputation(Reputation);
        }
    }
}